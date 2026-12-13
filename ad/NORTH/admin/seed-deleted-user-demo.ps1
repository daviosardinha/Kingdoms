# NORTH objective 14: synthetic deleted-user lifecycle demonstration.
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

$name = 'NK-Deleted-Demo'
$sam = 'nk.deleted.demo'
$parent = 'CN=Users,' + $domainDn
$deletedBase = 'CN=Deleted Objects,' + $domainDn

# Fail closed on collisions. Never delete or modify a pre-existing account.
$live = @(Get-ADObject -Server $server -SearchBase $domainDn -LDAPFilter '(|(cn=NK-Deleted-Demo)(sAMAccountName=nk.deleted.demo))')
if ($live.Count -ne 0) {
    throw 'Existing live object matches the reserved fixture name. No changes performed.'
}

$prior = @(Get-ADObject -Server $server -IncludeDeletedObjects -SearchBase $deletedBase -SearchScope OneLevel -LDAPFilter '(&(isDeleted=TRUE)(name=NK-Deleted-Demo*))' -Properties isDeleted,lastKnownParent,whenChanged)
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
    $created = New-ADUser -Server $server -Name $name -SamAccountName $sam -Path $parent -Enabled $false -PassThru
    $id = $created.ObjectGUID
    if (-not $id) {
        throw 'Created object GUID not available. Inspect the reserved fixture manually.'
    }

    $verified = Get-ADUser -Server $server -Identity $id
    if ($verified.Enabled -or $verified.SamAccountName -ine $sam -or
        $verified.DistinguishedName -ine ('CN=' + $name + ',' + $parent)) {
        throw 'New object identity or disabled state did not match. No deletion performed.'
    }

    # Delete only the newly created and verified synthetic object.
    Remove-ADUser -Server $server -Identity $id -Confirm:$false
    $record = Get-ADObject -Server $server -Identity $id -IncludeDeletedObjects -Properties isDeleted,lastKnownParent,whenChanged
    $status = 'CreatedAndDeleted'
}

if ($record.isDeleted -ne $true -or $record.ObjectClass -ne 'user' -or
    $record.lastKnownParent -ine $parent) {
    throw 'Synthetic deleted-object verification did not match the expected lifecycle.'
}

# Output only this known synthetic object's non-secret lifecycle metadata.
[ordered]@{
    Objective = '14'
    Status = $status
    Sample = $name
    ObjectClass = $record.ObjectClass
    IsDeleted = [bool]$record.isDeleted
    LastKnownParent = $record.lastKnownParent
    WhenChanged = $record.whenChanged.ToUniversalTime().ToString('o')
    AccessControl = 'Unchanged'
} | ConvertTo-Json
