[CmdletBinding()]
param(
    [ValidateSet('preflight','install','validate','exercise','reset','remove')]
    [string]$Action = 'preflight',
    [bool]$Execute = $false,
    [string]$RickonPassword = ''
)
$ErrorActionPreference = 'Stop'
if ($null -ne $Ansible -and $Action -in @('preflight','validate')) { $Ansible.Changed = $false }
Import-Module ActiveDirectory -ErrorAction Stop

# Opt-in NORTH child-domain fixture, never part of normal provisioning.
$server = 'winterfell.north.sevenkingdoms.local'
$base = 'DC=north,DC=sevenkingdoms,DC=local'
$deletedBase = "CN=Deleted Objects,$base"
$ouName = 'Archive Recovery Training'
$ou = "OU=$ouName,$base"
$groupName = 'NORTH Archive Recovery Operators'
$groupSam = 'NK-Archive-Recovery'
$fixtureSam = 'archive.trainee'
$marker = 'NORTH-P05-TOMBSTONE-v1'
$stateDir = 'C:\ProgramData\Kingdoms'
$stateFile = Join-Path $stateDir 'north-phase05-tombstone-owner.json'
$userClass = [guid]'bf967aba-0de6-11d0-a285-00aa003049e2'
$reanimate = [guid]'45ec5156-db7e-47bb-b53f-dbeb2d03c40f'
$allow = [System.Security.AccessControl.AccessControlType]::Allow
$inheritNone = [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None
$inheritDesc = [System.DirectoryServices.ActiveDirectorySecurityInheritance]::Descendents

$machine = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($env:COMPUTERNAME -ine 'WINTERFELL' -or -not $machine.PartOfDomain -or $machine.Domain -ine 'north.sevenkingdoms.local') {
    throw 'NORTH_TOMBSTONE_TARGET=FAIL: expected WINTERFELL in NORTH'
}
if ((Get-ADDomain -Server $server).DistinguishedName -ine $base) { throw 'NORTH_TOMBSTONE_DOMAIN=FAIL' }
$recycle = Get-ADOptionalFeature -Identity 'Recycle Bin Feature' -Server $server
if ($recycle.EnabledScopes -and @($recycle.EnabledScopes).Count -ne 0) { throw 'NORTH_TOMBSTONE_MODE=FAIL: AD Recycle Bin must be disabled for classic tombstone training' }
if ($Action -in @('install','exercise','reset','remove') -and -not $Execute) { throw 'NORTH_TOMBSTONE_WRITE=BLOCKED: explicit Execute=true required' }

function Get-Owner {
    if (-not (Test-Path -LiteralPath $stateFile)) { return $null }
    $o = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
    if ($o.schema -ne 1 -or $o.marker -cne $marker -or $o.domain -ine 'north.sevenkingdoms.local' -or $o.sam -cne $fixtureSam -or -not $o.guid) {
        throw 'NORTH_TOMBSTONE_OWNER=FAIL: owner manifest mismatch'
    }
    return $o
}
function Get-DeletedFixture {
    @(Get-ADObject -Server $server -SearchBase $deletedBase -IncludeDeletedObjects -LDAPFilter "(&(isDeleted=TRUE)(sAMAccountName=$fixtureSam))" -Properties lastKnownParent -ErrorAction Stop | Where-Object { $_.ObjectClass -eq 'user' })
}
function Get-LiveFixture {
    Get-ADUser -Filter "SamAccountName -eq '$fixtureSam'" -Server $server -ErrorAction Stop
}
function Assert-LiveOwnership($user, $owner) {
    if ($user -and (-not $owner -or "$($user.ObjectGUID)" -ine "$($owner.guid)" -or $user.DistinguishedName -notlike "*,$ou")) {
        throw 'NORTH_TOMBSTONE_COLLISION=FAIL: refusing to touch unrelated live account'
    }
}
function Get-FixtureGroup {
    $g = Get-ADGroup -Identity $groupSam -Server $server -Properties Description -ErrorAction SilentlyContinue
    if ($g -and $g.Description -cne $marker) { throw 'Fixture group collision' }
    return $g
}
function Get-FixtureOU {
    $o = Get-ADOrganizationalUnit -Identity $ou -Server $server -Properties Description -ErrorAction SilentlyContinue
    if ($o -and $o.Description -cne $marker) { throw 'Fixture OU collision' }
    return $o
}
function New-AceSpec($dn, $rights, $objType, $inheritance, $inheritedType) {
    $entry = [System.DirectoryServices.DirectoryEntry]::new("LDAP://$server/$dn")
    $security = $entry.ObjectSecurity
    $rule = [System.DirectoryServices.ActiveDirectoryAccessRule]::new($script:groupSid, $rights, $script:allow, $objType, $inheritance, $inheritedType)
    return @{ Entry=$entry; Security=$security; Rule=$rule }
}
function Test-AceMatch($a, $b) {
    return ($a.IdentityReference.Value -eq $b.IdentityReference.Value -and $a.AccessControlType -eq $b.AccessControlType -and [int]$a.ActiveDirectoryRights -eq [int]$b.ActiveDirectoryRights -and $a.ObjectType -eq $b.ObjectType -and $a.InheritedObjectType -eq $b.InheritedObjectType -and $a.InheritanceType -eq $b.InheritanceType -and -not $a.IsInherited)
}
function Set-Ace($spec, [bool]$remove) {
    $rules = @($spec.Security.GetAccessRules($true,$false,[System.Security.Principal.SecurityIdentifier]) | Where-Object { Test-AceMatch $_ $spec.Rule })
    if ($remove) {
        foreach ($rule in $rules) { $spec.Security.RemoveAccessRuleSpecific($rule) | Out-Null }
        if ($rules.Count) { $spec.Entry.ObjectSecurity = $spec.Security; $spec.Entry.CommitChanges() }
    } elseif (-not $rules.Count) {
        $spec.Security.AddAccessRule($spec.Rule)
        $spec.Entry.ObjectSecurity = $spec.Security
        $spec.Entry.CommitChanges()
    }
    $spec.Entry.Dispose()
}
function Get-PermissionSpecs {
    $script:groupSid = (Get-ADGroup -Identity $groupSam -Server $server).SID
    $read = [System.DirectoryServices.ActiveDirectoryRights]([int][System.DirectoryServices.ActiveDirectoryRights]::ListChildren -bor [int][System.DirectoryServices.ActiveDirectoryRights]::ReadProperty)
    @(
        (New-AceSpec $deletedBase $read ([guid]::Empty) $inheritNone ([guid]::Empty)),
        (New-AceSpec $base ([System.DirectoryServices.ActiveDirectoryRights]::ExtendedRight) $reanimate $inheritNone ([guid]::Empty)),
        (New-AceSpec $ou ([System.DirectoryServices.ActiveDirectoryRights]::CreateChild) $userClass $inheritNone ([guid]::Empty)),
        (New-AceSpec $ou ([System.DirectoryServices.ActiveDirectoryRights]::GenericAll) ([guid]::Empty) $inheritDesc $userClass)
    )
}
function Assert-Permissions {
    foreach ($spec in Get-PermissionSpecs) {
        $matching = @($spec.Security.GetAccessRules($true,$false,[System.Security.Principal.SecurityIdentifier]) | Where-Object { Test-AceMatch $_ $spec.Rule })
        $spec.Entry.Dispose()
        if ($matching.Count -ne 1) { throw 'NORTH_TOMBSTONE_ACL=FAIL: expected exact delegated ACE' }
    }
    $members = @(Get-ADGroupMember -Identity $groupSam -Server $server)
    if ($members.Count -ne 1 -or $members[0].SamAccountName -ne 'rickon.stark') { throw 'NORTH_TOMBSTONE_MEMBERSHIP=FAIL' }
    $priv = @((Get-ADPrincipalGroupMembership -Identity 'rickon.stark' -Server $server).Name)
    if ($priv -contains 'Domain Admins' -or $priv -contains 'Enterprise Admins' -or $priv -contains 'Administrators') {
        throw 'NORTH_TOMBSTONE_LEAST_PRIVILEGE=FAIL'
    }
}
function Get-RickonCredential {
    if (-not $RickonPassword) { throw 'RickonPassword required for validate/exercise' }
    $sec = ConvertTo-SecureString $RickonPassword -AsPlainText -Force
    [System.Management.Automation.PSCredential]::new('NORTH\rickon.stark',$sec)
}
function Assert-RickonRead($owner) {
    $cred = Get-RickonCredential
    $seen = @(Get-ADObject -Server $server -Credential $cred -SearchBase $deletedBase -IncludeDeletedObjects -LDAPFilter "(&(isDeleted=TRUE)(sAMAccountName=$fixtureSam))" -Properties lastKnownParent -ErrorAction Stop)
    if ($seen.Count -ne 1 -or "$($seen[0].ObjectGUID)" -ine "$($owner.guid)") { throw 'NORTH_TOMBSTONE_RICKON_READ=FAIL' }
    Write-Host 'NORTH_TOMBSTONE_RICKON_READ=PASS'
    return $seen[0]
}
function Remove-OwnedLive($owner) {
    $live = Get-LiveFixture
    Assert-LiveOwnership $live $owner
    if ($live) { Remove-ADUser -Identity $live.ObjectGUID -Server $server -Confirm:$false -ErrorAction Stop }
}

$owner = Get-Owner
if ($Action -eq 'preflight') {
    Get-FixtureGroup | Out-Null
    Get-FixtureOU | Out-Null
    $live = Get-LiveFixture
    Assert-LiveOwnership $live $owner
    if (-not $owner -and (@(Get-DeletedFixture).Count -gt 0 -or $live)) { throw 'Pre-existing fixture account collision' }
    Write-Output 'NORTH_TOMBSTONE_PREFLIGHT=PASS'
    return
}
if ($Action -eq 'install') {
    Get-FixtureGroup | Out-Null
    Get-FixtureOU | Out-Null
    if (-not (Get-FixtureOU)) {
        New-ADOrganizationalUnit -Name $ouName -Path $base -Description $marker -ProtectedFromAccidentalDeletion:$false -Server $server -ErrorAction Stop
    }
    if (-not (Get-FixtureGroup)) {
        New-ADGroup -Name $groupName -SamAccountName $groupSam -GroupScope Global -GroupCategory Security -Path "CN=Users,$base" -Description $marker -Server $server -ErrorAction Stop
    }
    $members = @(Get-ADGroupMember -Identity $groupSam -Server $server)
    if (@($members | Where-Object SamAccountName -ne 'rickon.stark').Count) { throw 'Unexpected operators; refusing membership changes' }
    if (-not @($members | Where-Object SamAccountName -eq 'rickon.stark').Count) {
        Add-ADGroupMember -Identity $groupSam -Members 'rickon.stark' -Server $server
    }
    foreach ($spec in Get-PermissionSpecs) { Set-Ace $spec $false }
    if (-not $owner) {
        if (@(Get-DeletedFixture).Count -gt 0 -or (Get-LiveFixture)) { throw 'Fixture name already used; refusing takeover' }
        New-ADUser -Name 'Mira Reed' -SamAccountName $fixtureSam -GivenName 'Mira' -Surname 'Reed' -Enabled:$false -Path $ou -Description $marker -Server $server -ErrorAction Stop
        $fresh = Get-LiveFixture
        if (-not $fresh -or $fresh.DistinguishedName -notlike "*,$ou") { throw 'Fixture creation failed' }
        New-Item -ItemType Directory -Path $stateDir -Force | Out-Null
        @{ schema=1; marker=$marker; sam=$fixtureSam; guid="$($fresh.ObjectGUID)"; domain='north.sevenkingdoms.local' } | ConvertTo-Json | Set-Content -LiteralPath $stateFile -Encoding UTF8
        $owner = Get-Owner
    }
    Remove-OwnedLive $owner
    $deleted = @(Get-DeletedFixture)
    if ($deleted.Count -ne 1 -or "$($deleted[0].ObjectGUID)" -ine "$($owner.guid)") { throw 'NORTH_TOMBSTONE_INSTALL=FAIL' }
    Assert-Permissions
    Write-Output 'NORTH_TOMBSTONE_INSTALL=PASS'
    return
}
if (-not $owner) { throw 'Fixture not installed; refusing action on unowned objects' }
if ($Action -eq 'reset') {
    Remove-OwnedLive $owner
    if (@(Get-DeletedFixture).Count -ne 1) { throw 'NORTH_TOMBSTONE_RESET=FAIL' }
    Write-Output 'NORTH_TOMBSTONE_RESET=PASS'
    return
}
if ($Action -eq 'remove') {
    Remove-OwnedLive $owner
    foreach ($spec in Get-PermissionSpecs) { Set-Ace $spec $true }
    if (Get-FixtureGroup) { Remove-ADGroup -Identity $groupSam -Server $server -Confirm:$false }
    $children = @(Get-ADObject -SearchBase $ou -SearchScope OneLevel -LDAPFilter '(objectClass=*)' -Server $server)
    if ($children.Count) { throw 'Fixture OU contains live objects; refusing to remove it' }
    if (Get-FixtureOU) { Remove-ADOrganizationalUnit -Identity $ou -Server $server -Confirm:$false }
    Remove-Item -LiteralPath $stateFile -Force
    Write-Output 'NORTH_TOMBSTONE_REMOVE=PASS (AD retains the tombstone until garbage collection)'
    return
}
Assert-Permissions
$deleted = @(Get-DeletedFixture)
if ($deleted.Count -ne 1 -or "$($deleted[0].ObjectGUID)" -ine "$($owner.guid)") { throw 'Deleted user fixture missing; run reset' }
$seen = Assert-RickonRead $owner
if ($Action -eq 'validate') {
    Write-Output 'NORTH_TOMBSTONE_VALIDATE=PASS (read-only)'
    return
}
# Controlled exercise as Rickon. Reset fixture even if a later proof fails.
$cred = Get-RickonCredential
$restored = $false
try {
    Restore-ADObject -Identity $seen.ObjectGUID -TargetPath $ou -Server $server -Credential $cred -Confirm:$false -ErrorAction Stop
    $restored = $true
    $live = Get-LiveFixture
    Assert-LiveOwnership $live $owner
    if (-not $live) { throw 'NORTH_TOMBSTONE_REANIMATION=FAIL' }
    Write-Output 'NORTH_TOMBSTONE_REANIMATION=PASS'
    # Classic tombstones lose passwords; prove separately that Rickon can reset/enable
    # only the restored training identity through the inherited user-object ACE.
    $alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789!@#%'
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 32
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $password = -join ($bytes | ForEach-Object { $alphabet[[int]$_ % $alphabet.Length] })
    $secret = ConvertTo-SecureString $password -AsPlainText -Force
    Set-ADAccountPassword -Identity $live.ObjectGUID -Reset -NewPassword $secret -Server $server -Credential $cred -ErrorAction Stop
    Enable-ADAccount -Identity $live.ObjectGUID -Server $server -Credential $cred -ErrorAction Stop
    $check = Get-ADUser -Identity $live.ObjectGUID -Server $server -Properties Enabled
    if (-not $check.Enabled) { throw 'Restored user remained disabled' }
    $netCredential = [System.Net.NetworkCredential]::new($fixtureSam,$password,'NORTH')
    $connection = [System.DirectoryServices.Protocols.LdapConnection]::new($server,$netCredential,[System.DirectoryServices.Protocols.AuthType]::Negotiate)
    try { $connection.Bind() } finally { $connection.Dispose() }
    Write-Output 'NORTH_TOMBSTONE_RESTORED_IDENTITY_BIND=PASS'
}
finally {
    if ($restored) {
        Remove-OwnedLive $owner
        Write-Output 'NORTH_TOMBSTONE_EXERCISE_RESET=PASS'
    }
}
if (@(Get-DeletedFixture).Count -ne 1) { throw 'Tombstone missing after exercise' }
Write-Output 'NORTH_TOMBSTONE_EXERCISE=PASS'
