[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('apply', 'validate', 'remove')]
    [string]$Action = 'validate'
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false

$domain = 'north.sevenkingdoms.local'
$dcFqdn = 'winterfell.north.sevenkingdoms.local'
$schemaMaster = 'kingslanding.sevenkingdoms.local'
$schemaNc = 'CN=Schema,CN=Configuration,DC=sevenkingdoms,DC=local'
$configNc = 'CN=Configuration,DC=sevenkingdoms,DC=local'
$lapsExtendedRightDn = "CN=ms-LAPS-Encrypted-Password-Attributes,CN=Extended-Rights,$configNc"
$lapsPropertySetGuid = 'f3531ec6-6330-4f8e-8d39-7a671fbac605'
$kdsContainer = 'CN=Master Root Keys,CN=Group Key Distribution Service,CN=Services,CN=Configuration,DC=sevenkingdoms,DC=local'

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($system.Name -ine 'WINTERFELL' -or
    $system.Domain -ine $domain -or
    $system.DomainRole -lt 4) {
    throw 'NORTH Phase 05/06 LAPS/gMSA KDS phase requires WINTERFELL domain controller in north.sevenkingdoms.local.'
}

Import-Module ActiveDirectory -ErrorAction Stop

function Test-LapsExtendedRightLocal {
    try {
        $right = Get-ADObject -Identity $lapsExtendedRightDn -Server $dcFqdn `
            -Properties rightsGuid,validAccesses -ErrorAction Stop
        return ([string]$right.rightsGuid -ieq $lapsPropertySetGuid -and [int]$right.validAccesses -eq 48)
    } catch {
        return $false
    }
}

function Sync-LapsSchemaPartitionsIfNeeded {
    if (Test-LapsExtendedRightLocal) {
        return
    }
    if ($Ansible.CheckMode) {
        $Ansible.Changed = $true
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_REPLICATION=WOULD_SYNC'
        return
    }
    foreach ($nc in @($schemaNc, $configNc)) {
        $output = & repadmin.exe /replicate $dcFqdn $schemaMaster $nc 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "AD replication of '$nc' from $schemaMaster to ${dcFqdn} failed: $($output -join ' ')"
        }
    }
    $deadline = (Get-Date).AddSeconds(60)
    do {
        if (Test-LapsExtendedRightLocal) {
            break
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if (-not (Test-LapsExtendedRightLocal)) {
        throw "LAPS extended right '$lapsExtendedRightDn' did not replicate to $dcFqdn."
    }
    $Ansible.Changed = $true
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_SCHEMA_REPLICATION=SYNCED'
}

if ($Action -eq 'apply') {
    Sync-LapsSchemaPartitionsIfNeeded
}

function Get-KdsRootKeyCount {
    $keys = @(Get-ADObject -SearchBase $kdsContainer -SearchScope OneLevel `
        -LDAPFilter '(objectClass=*)' -Server $dcFqdn -ErrorAction Stop)
    return $keys.Count
}

$count = Get-KdsRootKeyCount
if ($Action -eq 'remove') {
    # The forest KDS root key is bootstrap state retained after fixture removal.
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS=RETAINED'
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_KDS_COUNT=$count"
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS_REMOVE=PASS'
    return
}

if ($count -gt 0) {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS=PRESENT'
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_KDS_COUNT=$count"
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS_RESULT=PASS'
    return
}

if ($Action -eq 'validate') {
    throw "NORTH forest KDS root key container '$kdsContainer' has no root keys."
}

$Ansible.Changed = $true
if ($Ansible.CheckMode) {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS=WOULD_CREATE'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS_RESULT=WOULD_APPLY'
    return
}

# A backdated key is effective immediately for gMSA/LAPS password encryption.
# Add-KdsRootKey has no -Server/-Credential; it runs as the forest-root admin.
Add-KdsRootKey -EffectiveTime (Get-Date).AddHours(-10) -Confirm:$false -ErrorAction Stop

$deadline = (Get-Date).AddSeconds(60)
do {
    Start-Sleep -Seconds 2
    $count = Get-KdsRootKeyCount
    if ($count -gt 0) {
        break
    }
} while ((Get-Date) -lt $deadline)

if ($count -le 0) {
    throw "NORTH forest KDS root key was not created in '$kdsContainer'."
}

Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS=CREATED'
Write-Output "NORTH_PHASE05_06_LAPS_GMSA_KDS_COUNT=$count"
Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_KDS_RESULT=PASS'
