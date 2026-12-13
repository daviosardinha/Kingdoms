# NORTH objective 14: reaper_svc synthetic deleted-user illustration.
# Run only through an authorized administrative workflow on WINTERFELL.
# This script does not change any ACL, user rights, schema, or retention policy.
[CmdletBinding()]
param([switch]$Apply)

$ErrorActionPreference = 'Stop'
if (-not $Apply) {
    throw 'Explicit -Apply required to create and delete the synthetic disabled user.'
}

$cs = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'WINTERFELL' -or
    $cs.Domain -ine 'north.sevenkingdoms.local' -or
    -not $cs.PartOfDomain -or $cs.DomainRole -notin @(4,5)) {
    throw 'Unexpected guest identity. No directory changes performed.'
}

Import-Module ActiveDirectory -ErrorAction Stop
$server = 'localhost'
$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'
$root = Get-ADRootDSE -Server $server
if ($root.defaultNamingContext -ine $domainDn) {
    throw 'Unexpected directory naming context.'
}

$name = 'reaper_svc'
$sam = 'reaper_svc'
$parent = 'CN=Users,' + $domainDn
$deletedBase = 'CN=Deleted Objects,' + $domainDn
# Fictional, non-working canary for a student-only training exercise.
$description = 'Legacy Pass: Reaper123 Vault!'

# Deletion strips description without the AD Recycle Bin. This is a
# forest-wide irreversible feature, so never enable it from this fixture.
$feature = Get-ADOptionalFeature -Identity 'Recycle Bin Feature' -Server $server -ErrorAction Stop
$enabledScopes = @($feature.EnabledScopes | Where-Object { $_ -and "$_".Trim() })
if ($enabledScopes.Count -eq 0) {
    # Return a machine-readable blocker without touching any AD user.
    [ordered]@{
        Objective = '14'
        Status = 'BlockedRecycleBin'
        Sample = 'reaper_svc'
        Changed = $false
    } | ConvertTo-Json
    return
}


# Fail closed on collisions. Never delete or modify a pre-existing account.
$live = @(Get-ADObject -Server $server -SearchBase $domainDn -LDAPFilter '(|(cn=reaper_svc)(sAMAccountName=reaper_svc))')
if ($live.Count -ne 0) {
    throw 'Existing live object matches the reserved fixture name. No changes performed.'
}

$prior = @(Get-ADObject -Server $server -IncludeDeletedObjects -SearchBase $deletedBase -SearchScope OneLevel -LDAPFilter '(&(isDeleted=TRUE)(name=reaper_svc*))' -Properties isDeleted,lastKnownParent,whenChanged,description)
if ($prior.Count -gt 1) {
    throw 'Multiple matching deleted objects. No changes performed.'
}

if ($prior.Count -eq 1) {
    $record = $prior[0]
    if ($record.ObjectClass -ne 'user' -or
        $record.lastKnownParent -ine $parent -or
        $record.Name -notlike ($name + [char]10 + 'DEL:*')) {
        throw 'Existing deleted object is not the expected synthetic fixture.'
    }
    $status = 'ExistingFixture'
} else {
    # Disabled at creation, no password, privileges, delegation or extra groups.
    $created = New-ADUser -Server $server -Name $name -SamAccountName $sam -Description $description -Path $parent -Enabled $false -PassThru
    $id = $created.ObjectGUID
    if (-not $id) {
        throw 'Created object GUID not available. Inspect the reserved fixture manually.'
    }

    $verified = Get-ADUser -Server $server -Identity $id -Properties Description
    if ($verified.Enabled -or $verified.SamAccountName -ine $sam -or
        $verified.DistinguishedName -ine ('CN=' + $name + ',' + $parent) -or
        $verified.Description -cne $description) {
        throw 'New object identity or disabled state did not match. No deletion performed.'
    }

    # Delete only the newly created and verified synthetic object.
    Remove-ADUser -Server $server -Identity $id -Confirm:$false
    $record = Get-ADObject -Server $server -Identity $id -IncludeDeletedObjects -Properties isDeleted,lastKnownParent,whenChanged,description
    $status = 'CreatedAndDeleted'
}

if ($record.isDeleted -ne $true -or $record.ObjectClass -ne 'user' -or
    $record.lastKnownParent -ine $parent -or
    $record.Description -cne $description) {
    throw 'Synthetic deleted-object verification did not match the expected lifecycle.'
}

# Output only this known synthetic object's non-secret lifecycle metadata.
[ordered]@{
    Objective = '14'
    Status = $status
    Sample = $name
    Description = $record.Description
    DescriptionPreserved = $true
    RecycleBin = 'Enabled'
    ObjectClass = $record.ObjectClass
    IsDeleted = [bool]$record.isDeleted
    LastKnownParent = $record.lastKnownParent
    WhenChanged = $record.whenChanged.ToUniversalTime().ToString('o')
    AccessControl = 'Unchanged'
} | ConvertTo-Json
