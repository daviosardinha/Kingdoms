[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('apply', 'validate', 'remove')]
    [string]$Action = 'validate',

    [Parameter(Mandatory = $true)]
    [System.Management.Automation.PSCredential]$ReaderCredential
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false

Import-Module LAPS -ErrorAction Stop

$domain = 'north.sevenkingdoms.local'
$dcFqdn = 'winterfell.north.sevenkingdoms.local'
$computerName = 'WS01'
$accountName = 'lapsadmin'
$accountDescription = 'Kingdoms NORTH Phase05/06 lapsadmin fixture'
$policySubKey = 'Software\Microsoft\Windows\CurrentVersion\Policies\LAPS'
$policyPath = "HKLM:\$policySubKey"
$markerSubKey = 'SOFTWARE\GOAD-Kingdoms\Phase05_06_LapsGmsa'
$markerPath = "HKLM:\$markerSubKey"
$markerOwner = 'Kingdoms NORTH Phase 05/06 LAPS/gMSA fixture'

$desiredPolicy = [ordered]@{
    BackupDirectory = @{ Kind = 'DWord'; Value = 2 }
    AdministratorAccountName = @{ Kind = 'String'; Value = $accountName }
    PasswordAgeDays = @{ Kind = 'DWord'; Value = 30 }
    PasswordLength = @{ Kind = 'DWord'; Value = 20 }
    PasswordComplexity = @{ Kind = 'DWord'; Value = 4 }
    ADPasswordEncryptionEnabled = @{ Kind = 'DWord'; Value = 1 }
    ADPasswordEncryptionPrincipal = @{ Kind = 'String'; Value = 'NORTH\samwell.tarly' }
}

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($system.PartOfDomain -ne $true -or
    $system.Name -ine $computerName -or
    $system.Domain -ine $domain) {
    throw 'NORTH Phase 05/06 LAPS/gMSA workstation phase requires WS01 in north.sevenkingdoms.local.'
}

$registryBase = [Microsoft.Win32.Registry]::LocalMachine

function Get-RegistryValueInfo {
    param(
        [Parameter(Mandatory = $true)][string]$SubKey,
        [Parameter(Mandatory = $true)][string]$Name
    )
    $key = $registryBase.OpenSubKey($SubKey, $false)
    if ($null -eq $key) {
        return $null
    }
    try {
        if (-not (@($key.GetValueNames()) -contains $Name)) {
            return $null
        }
        return [pscustomobject]@{
            Kind = $key.GetValueKind($Name)
            Value = $key.GetValue($Name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        }
    } finally {
        $key.Close()
    }
}

function Get-PolicyValueInfos {
    $key = $registryBase.OpenSubKey($policySubKey, $false)
    if ($null -eq $key) {
        return @()
    }
    try {
        $result = @()
        foreach ($name in @($key.GetValueNames())) {
            $result += [pscustomobject]@{
                Name = $name
                Kind = $key.GetValueKind($name)
                Value = $key.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            }
        }
        return $result
    } finally {
        $key.Close()
    }
}

function Get-FixtureMarker {
    $value = Get-RegistryValueInfo -SubKey $markerSubKey -Name 'Ownership'
    if ($null -eq $value) {
        return $null
    }
    return [string]$value.Value
}

function Test-PolicyValueMatches {
    param([Parameter(Mandatory = $true)][string]$Name)
    $spec = $desiredPolicy[$Name]
    $actual = Get-RegistryValueInfo -SubKey $policySubKey -Name $Name
    if ($null -eq $actual) {
        return $false
    }
    $expectedKind = if ($spec.Kind -eq 'DWord') {
        [Microsoft.Win32.RegistryValueKind]::DWord
    } else {
        [Microsoft.Win32.RegistryValueKind]::String
    }
    if ($actual.Kind -ne $expectedKind) {
        return $false
    }
    if ($spec.Kind -eq 'DWord') {
        return ([int]$actual.Value -eq [int]$spec.Value)
    }
    return ([string]$actual.Value -ceq [string]$spec.Value)
}

function Set-RegistryValue {
    param(
        [Parameter(Mandatory = $true)][string]$SubKey,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Kind,
        [Parameter(Mandatory = $true)]$Value
    )
    $key = $registryBase.CreateSubKey($SubKey)
    try {
        if ($Kind -eq 'DWord') {
            $key.SetValue($Name, [int]$Value, [Microsoft.Win32.RegistryValueKind]::DWord)
        } else {
            $key.SetValue($Name, [string]$Value, [Microsoft.Win32.RegistryValueKind]::String)
        }
    } finally {
        $key.Close()
    }
}

function Remove-RegistryValueIfPresent {
    param(
        [Parameter(Mandatory = $true)][string]$SubKey,
        [Parameter(Mandatory = $true)][string]$Name
    )
    $key = $registryBase.OpenSubKey($SubKey, $true)
    if ($null -eq $key) {
        return $false
    }
    try {
        if (-not (@($key.GetValueNames()) -contains $Name)) {
            return $false
        }
        $key.DeleteValue($Name, $false)
        return $true
    } finally {
        $key.Close()
    }
}

function Remove-RegistryKeyIfEmpty {
    param([Parameter(Mandatory = $true)][string]$SubKey)
    $key = $registryBase.OpenSubKey($SubKey, $false)
    if ($null -eq $key) {
        return $false
    }
    try {
        $empty = (@($key.GetValueNames()).Count -eq 0 -and @($key.GetSubKeyNames()).Count -eq 0)
    } finally {
        $key.Close()
    }
    if ($empty) {
        Remove-Item -LiteralPath "HKLM:\$SubKey" -Force -ErrorAction Stop
        return $true
    }
    return $false
}

function Get-LapsAdminAccount {
    return Get-LocalUser -Name $accountName -ErrorAction SilentlyContinue
}

function Get-AdminGroupName {
    return (Get-LocalGroup -SID 'S-1-5-32-544' -ErrorAction Stop).Name
}

function Test-IsLocalAdminMember {
    param([Parameter(Mandatory = $true)]$User)
    $groupName = Get-AdminGroupName
    $members = @(Get-LocalGroupMember -Group $groupName -ErrorAction Stop)
    foreach ($member in $members) {
        if ($member.SID -and $member.SID.Value -eq $User.SID.Value) {
            return $true
        }
        if ([string]$member.Name -ieq "$env:COMPUTERNAME\$accountName") {
            return $true
        }
    }
    return $false
}

function Get-LapsReaderInfo {
    $results = @(Get-LAPSADPassword -Identity $computerName `
        -Credential $ReaderCredential -DecryptionCredential $ReaderCredential `
        -DomainController $dcFqdn -AsPlainText -ErrorAction Stop)
    $primary = @($results | Where-Object { [string]$_.Source -eq 'EncryptedPassword' })
    if ($primary.Count -ne 1) {
        throw "Expected one EncryptedPassword LAPS result for '$computerName'; found $($primary.Count)."
    }
    return $primary[0]
}

function Test-LapsBackupReady {
    try {
        $info = Get-LapsReaderInfo
    } catch {
        return $false
    }
    return (
        [string]$info.DecryptionStatus -eq 'Success' -and
        [string]$info.Account -ieq $accountName -and
        $null -ne $info.Password -and
        ([string]$info.Password).Length -eq 20
    )
}

function Assert-LapsBackupReady {
    $info = Get-LapsReaderInfo
    if ([string]$info.DecryptionStatus -ne 'Success') {
        throw "samwell.tarly could not decrypt the WS01 LAPS password: status=$($info.DecryptionStatus); authorizedDecryptor=$($info.AuthorizedDecryptor)."
    }
    if ([string]$info.Account -ine $accountName) {
        throw "WS01 LAPS password belongs to '$($info.Account)'; expected '$accountName'."
    }
    if ($null -eq $info.Password -or ([string]$info.Password).Length -ne 20) {
        throw "WS01 LAPS password length is not the expected 20."
    }
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_LAPS_SOURCE=EncryptedPassword'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_LAPS_DECRYPTION=Success'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_LAPS_ACCOUNT=lapsadmin'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_LAPS_PASSWORD_LENGTH=20'
}

$marker = Get-FixtureMarker
if ($null -ne $marker -and $marker -cne $markerOwner) {
    throw "Existing fixture registry marker '$markerPath' has unexpected ownership value '$marker'; refusing to modify it."
}

$policyInfos = @(Get-PolicyValueInfos)
$policyHasAnyValue = (@($policyInfos | Where-Object { $_.Name -ne '' }).Count -gt 0)
if ($null -eq $marker -and $policyHasAnyValue) {
    throw "Existing LAPS policy values were found at '$policyPath' without the fixture ownership marker; refusing to modify them."
}

if ($Action -eq 'remove') {
    $localChanged = $false

    if ($null -eq $marker -and -not $policyHasAnyValue) {
        # Nothing owned is present in policy/marker state.
    } else {
        foreach ($name in $desiredPolicy.Keys) {
            if ($null -ne (Get-RegistryValueInfo -SubKey $policySubKey -Name $name)) {
                $localChanged = $true
                if (-not $Ansible.CheckMode) {
                    [void](Remove-RegistryValueIfPresent -SubKey $policySubKey -Name $name)
                }
            }
        }
        if ($null -ne $marker) {
            $localChanged = $true
            if (-not $Ansible.CheckMode) {
                Remove-Item -LiteralPath $markerPath -Recurse -Force -ErrorAction Stop
            }
        }
        if (-not $Ansible.CheckMode) {
            [void](Remove-RegistryKeyIfEmpty -SubKey $policySubKey)
        }
    }

    $user = Get-LapsAdminAccount
    if ($null -ne $user) {
        if ([string]$user.Description -cne $accountDescription) {
            throw "Existing local account '$accountName' does not carry the Kingdoms NORTH fixture ownership description; refusing to remove it."
        }
        $localChanged = $true
        if (-not $Ansible.CheckMode) {
            if (Test-IsLocalAdminMember -User $user) {
                Remove-LocalGroupMember -Group (Get-AdminGroupName) -Member $user -ErrorAction Stop
            }
            Remove-LocalUser -Name $accountName -ErrorAction Stop
            if ($null -ne (Get-LapsAdminAccount)) {
                throw "Local account '$accountName' still exists after removal."
            }
        }
    }

    if ($localChanged) {
        $Ansible.Changed = $true
        if ($Ansible.CheckMode) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=WOULD_REMOVE'
        } else {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=REMOVED'
        }
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=ABSENT'
    }
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION_REMOVE=PASS'
    return
}

if ($Action -eq 'validate') {
    if ($null -eq $marker) {
        throw "Fixture ownership marker '$markerPath' is absent."
    }
    foreach ($name in $desiredPolicy.Keys) {
        if (-not (Test-PolicyValueMatches -Name $name)) {
            throw "WS01 LAPS policy value '$name' is missing or does not match the expected type/value."
        }
    }
    $user = Get-LapsAdminAccount
    if ($null -eq $user) {
        throw "Dedicated local administrator '$accountName' is absent."
    }
    if ([string]$user.Description -cne $accountDescription) {
        throw "Local account '$accountName' does not carry the fixture ownership description."
    }
    if (-not $user.Enabled) {
        throw "Local account '$accountName' is disabled."
    }
    if (-not (Test-IsLocalAdminMember -User $user)) {
        throw "Local account '$accountName' is not a member of Administrators."
    }
    Assert-LapsBackupReady
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACCOUNT=lapsadmin'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_POLICY=PRESENT'
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=PASS'
    return
}

# apply
$applyChanged = $false
if ($null -eq $marker) {
    $applyChanged = $true
    $Ansible.Changed = $true
    if (-not $Ansible.CheckMode) {
        Set-RegistryValue -SubKey $markerSubKey -Name 'Ownership' -Kind String -Value $markerOwner
    }
}
foreach ($name in $desiredPolicy.Keys) {
    if (-not (Test-PolicyValueMatches -Name $name)) {
        $applyChanged = $true
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            $spec = $desiredPolicy[$name]
            Set-RegistryValue -SubKey $policySubKey -Name $name -Kind $spec.Kind -Value $spec.Value
        }
    }
}

$user = Get-LapsAdminAccount
if ($null -ne $user -and [string]$user.Description -cne $accountDescription) {
    throw "Existing local account '$accountName' does not carry the Kingdoms NORTH fixture ownership description; refusing to modify it."
}
if ($null -eq $user) {
    $applyChanged = $true
    $Ansible.Changed = $true
    if (-not $Ansible.CheckMode) {
        $random = 'K' + [Guid]::NewGuid().ToString('N').Substring(0, 12) + '!aA1'
        $securePassword = ConvertTo-SecureString -String $random -AsPlainText -Force
        New-LocalUser -Name $accountName -Password $securePassword `
            -FullName 'LAPS Fixture Administrator' -Description $accountDescription `
            -AccountNeverExpires -PasswordNeverExpires | Out-Null
        $user = Get-LapsAdminAccount
        if ($null -eq $user) {
            throw "Dedicated local administrator '$accountName' was not created."
        }
        if (-not $user.Enabled) {
            Enable-LocalUser -Name $accountName
        }
        Add-LocalGroupMember -Group (Get-AdminGroupName) -Member $user -ErrorAction Stop
    }
} else {
    if (-not $user.Enabled) {
        $applyChanged = $true
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            Enable-LocalUser -Name $accountName
        }
    }
    if (-not (Test-IsLocalAdminMember -User $user)) {
        $applyChanged = $true
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            Add-LocalGroupMember -Group (Get-AdminGroupName) -Member $user -ErrorAction Stop
        }
    }
}

if ($Ansible.CheckMode) {
    if ($applyChanged) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=WOULD_APPLY'
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=PRESENT'
    }
    return
}

if (-not (Test-LapsBackupReady)) {
    $deadline = (Get-Date).AddSeconds(120)
    $attempt = 0
    do {
        if ($attempt -eq 0 -or $attempt -eq 5) {
            Invoke-LapsPolicyProcessing -ErrorAction Stop
        }
        Start-Sleep -Seconds 3
        $attempt++
        if (Test-LapsBackupReady) {
            break
        }
    } while ((Get-Date) -lt $deadline)
}

if (-not (Test-LapsBackupReady)) {
    throw 'Windows LAPS did not produce a readable encrypted AD backup for WS01 within the timeout. Ensure the schema, KDS root key, gMSA, and WS01 object ACEs were applied.'
}

Assert-LapsBackupReady

$user = Get-LapsAdminAccount
if ($null -eq $user) {
    throw "Local account '$accountName' is absent after apply."
}
if ([string]$user.Description -cne $accountDescription) {
    throw "Local account '$accountName' lost the fixture ownership description."
}
if (-not $user.Enabled) {
    throw "Local account '$accountName' is disabled after apply."
}
if (-not (Test-IsLocalAdminMember -User $user)) {
    throw "Local account '$accountName' is not a member of Administrators after apply."
}
foreach ($name in $desiredPolicy.Keys) {
    if (-not (Test-PolicyValueMatches -Name $name)) {
        throw "WS01 LAPS policy value '$name' did not converge."
    }
}

Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACCOUNT=lapsadmin'
Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_POLICY=APPLIED'
if ($applyChanged) {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=APPLIED'
} else {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=PRESENT'
}
