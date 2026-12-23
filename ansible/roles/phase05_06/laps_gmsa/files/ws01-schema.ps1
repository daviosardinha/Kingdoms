[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('apply', 'validate', 'remove')]
    [string]$Action = 'validate',

    [Parameter(Mandatory = $true)]
    [System.Management.Automation.PSCredential]$ForestCredential
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false

$domain = 'north.sevenkingdoms.local'
$dcFqdn = 'winterfell.north.sevenkingdoms.local'
$schemaMaster = 'kingslanding.sevenkingdoms.local'
$lapsLdapAttributes = @(
    'msLAPS-Password',
    'msLAPS-PasswordExpirationTime',
    'msLAPS-EncryptedPassword',
    'msLAPS-EncryptedPasswordHistory',
    'msLAPS-EncryptedDSRMPassword',
    'msLAPS-EncryptedDSRMPasswordHistory'
)
$lapsPropertySetGuid = 'f3531ec6-6330-4f8e-8d39-7a671fbac605'

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($system.PartOfDomain -ne $true -or
    $system.Name -ine 'WS01' -or
    $system.Domain -ine $domain) {
    throw 'NORTH Phase 05/06 LAPS/gMSA schema phase requires WS01 in north.sevenkingdoms.local.'
}

function Open-ForestLdapEntry {
    param([Parameter(Mandatory = $true)][string]$Path)
    return New-Object System.DirectoryServices.DirectoryEntry(
        $Path,
        $ForestCredential.UserName,
        $ForestCredential.GetNetworkCredential().Password,
        [System.DirectoryServices.AuthenticationTypes]::Secure
    )
}

function Find-LdapObject {
    param(
        [Parameter(Mandatory = $true)][string]$BaseDn,
        [Parameter(Mandatory = $true)][string]$Filter,
        [Parameter(Mandatory = $true)][string[]]$Properties
    )
    $root = Open-ForestLdapEntry -Path "LDAP://$dcFqdn/$BaseDn"
    $searcher = New-Object System.DirectoryServices.DirectorySearcher($root)
    $searcher.Filter = $Filter
    $searcher.SearchScope = [System.DirectoryServices.SearchScope]::Subtree
    foreach ($property in $Properties) {
        [void]$searcher.PropertiesToLoad.Add($property)
    }
    try {
        return $searcher.FindOne()
    } finally {
        $searcher.Dispose()
        $root.Dispose()
    }
}

function Get-LapsSchemaState {
    param([string]$ExtendedRightServer = $dcFqdn)
    $rootDse = Open-ForestLdapEntry -Path "LDAP://$dcFqdn/RootDSE"
    try {
        $schemaNc = [string]$rootDse.Properties['schemaNamingContext'][0]
        $configNc = [string]$rootDse.Properties['configurationNamingContext'][0]
    } finally {
        $rootDse.Dispose()
    }

    $missingAttributes = @()
    foreach ($ldapName in $lapsLdapAttributes) {
        $found = Find-LdapObject -BaseDn $schemaNc -Filter "(lDAPDisplayName=$ldapName)" -Properties @('lDAPDisplayName')
        if ($null -eq $found) {
            $missingAttributes += $ldapName
        }
    }

    $extendedRightOk = $false
    $rightPath = "CN=ms-LAPS-Encrypted-Password-Attributes,CN=Extended-Rights,$configNc"
    try {
        $right = Open-ForestLdapEntry -Path "LDAP://$ExtendedRightServer/$rightPath"
        try {
            $rightsGuid = [string]$right.Properties['rightsGuid'][0]
            $validAccesses = [int]$right.Properties['validAccesses'][0]
            $extendedRightOk = ($rightsGuid -ieq $lapsPropertySetGuid -and $validAccesses -eq 48)
        } finally {
            $right.Dispose()
        }
    } catch {
        $extendedRightOk = $false
    }

    $mayContainOk = $false
    $computerSchema = Find-LdapObject -BaseDn $schemaNc -Filter '(lDAPDisplayName=computer)' -Properties @('mayContain')
    if ($null -ne $computerSchema) {
        $mayContain = @($computerSchema.Properties['maycontain'] | ForEach-Object { [string]$_ })
        $missingMayContain = @($lapsLdapAttributes | Where-Object { $_ -notin $mayContain })
        $mayContainOk = ($missingMayContain.Count -eq 0)
    }

    $complete = ($missingAttributes.Count -eq 0 -and $extendedRightOk -and $mayContainOk)
    return [pscustomobject]@{
        Complete = $complete
        MissingAttributes = $missingAttributes
        ExtendedRight = $extendedRightOk
        MayContain = $mayContainOk
    }
}

function Test-TcpPort {
    param(
        [Parameter(Mandatory = $true)][string]$ComputerName,
        [Parameter(Mandatory = $true)][int]$Port,
        [int]$TimeoutMs = 5000
    )
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($ComputerName, $Port, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
            return $false
        }
        $client.EndConnect($async)
        return $client.Connected
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

if ($Action -eq 'remove') {
    # The forest schema is bootstrap state. Removal intentionally leaves it in place
    # so exercise-mode validation/removal never needs WS01->dc01 access.
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=RETAINED'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_REMOVE=PASS'
    return
}

$schemaState = Get-LapsSchemaState
if ($schemaState.Complete) {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=PRESENT'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_RESULT=PASS'
    return
}

if ($Action -eq 'validate') {
    throw ("NORTH LAPS schema is incomplete: missingAttributes={0}; extendedRight={1}; computerMayContain={2}." -f `
        ($schemaState.MissingAttributes -join ','), $schemaState.ExtendedRight, $schemaState.MayContain)
}

$Ansible.Changed = $true
if ($Ansible.CheckMode) {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=WOULD_EXTEND'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_RESULT=WOULD_APPLY'
    return
}

if (-not (Test-TcpPort -ComputerName $schemaMaster -Port 389 -TimeoutMs 5000)) {
    throw "LAPS schema is absent and WS01 cannot reach schema master '$schemaMaster' on TCP 389. Put the NORTH lab in provisioning mode (GOAD_LAB_PROFILE=NORTH ./scripts/lab-mode.sh provisioning) before extending the schema; exercise mode intentionally blocks WS01->dc01."
}

Import-Module LAPS -ErrorAction Stop
Update-LAPSADSchema -Credential $ForestCredential -Confirm:$false -ErrorAction Stop

$deadline = (Get-Date).AddSeconds(120)
do {
    Start-Sleep -Seconds 3
    # Verify against the schema master that just received the update; the
    # Configuration NC extended right replicates to dc02 on its own schedule.
    $schemaState = Get-LapsSchemaState -ExtendedRightServer $schemaMaster
    if ($schemaState.Complete) {
        break
    }
} while ((Get-Date) -lt $deadline)

if (-not $schemaState.Complete) {
    throw ("NORTH LAPS schema update did not converge: missingAttributes={0}; extendedRight={1}; computerMayContain={2}." -f `
        ($schemaState.MissingAttributes -join ','), $schemaState.ExtendedRight, $schemaState.MayContain)
}

Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA=EXTENDED'
Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_RESULT=PASS'
