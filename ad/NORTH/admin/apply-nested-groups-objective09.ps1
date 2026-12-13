# NORTH Objective 09: apply only the two training nested groups on WINTERFELL.
# Deliberately separate from broad AD provisioning and other NORTH objectives.
# Existing Stark and Rickon accounts, ACLs, credentials and network are unchanged.
[CmdletBinding()]
param([switch]$Apply)

$ErrorActionPreference = 'Stop'
if (-not $Apply) { throw 'Explicit -Apply required for the fixed NORTH nested-group fixture.' }

$computer = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'WINTERFELL' -or
    $computer.Domain -ine 'north.sevenkingdoms.local' -or
    -not $computer.PartOfDomain -or $computer.DomainRole -notin @(4, 5)) {
    throw 'Unexpected guest identity; no directory changes.'
}

Import-Module ActiveDirectory -ErrorAction Stop
$server = 'localhost'
$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'
$root = Get-ADRootDSE -Server $server
if ($root.defaultNamingContext -ine $domainDn) {
    throw 'Unexpected AD naming context; no directory changes.'
}

$parent = 'CN=Users,' + $domainDn
$starkDn = 'CN=Stark,' + $parent
$houseDn = 'CN=Winterfell Household,' + $parent
$loyalDn = 'CN=North Loyalists,' + $parent
$rickonDn = 'CN=rickon.stark,' + $parent
$eddardDn = 'CN=eddard.stark,' + $parent

# Prove the existing baseline before any changes.
$stark = Get-ADGroup -Identity $starkDn -Server $server -Properties member -ErrorAction Stop
$rickon = Get-ADUser -Identity $rickonDn -Server $server -ErrorAction Stop
$eddard = Get-ADUser -Identity $eddardDn -Server $server -ErrorAction Stop
if ($stark.GroupScope -ne 'Global' -or $stark.GroupCategory -ne 'Security' -or
    $rickon.SamAccountName -ine 'rickon.stark' -or
    $eddard.SamAccountName -ine 'eddard.stark' -or
    @($stark.member) -notcontains $rickon.DistinguishedName) {
    throw 'Stark/Rickon/Eddard baseline did not match; no directory changes.'
}

# Reject collisions anywhere else in the domain, including non-group objects.
$found = @(Get-ADObject -Server $server -SearchBase $domainDn -SearchScope Subtree -LDAPFilter '(|(cn=Winterfell Household)(cn=North Loyalists))' -Properties objectClass)
foreach ($item in $found) {
    if ($item.DistinguishedName -ine $houseDn -and
        $item.DistinguishedName -ine $loyalDn) {
        throw 'Nested-group name collision at an unexpected path.'
    }
    if ($item.ObjectClass -ne 'group') {
        throw 'Target name is occupied by a non-group object.'
    }
}

# Existing target groups may only be the intended empty/incomplete fixture.
foreach ($name in @('Winterfell Household', 'North Loyalists')) {
    $dn = if ($name -eq 'Winterfell Household') { $houseDn } else { $loyalDn }
    $expectedChild = if ($name -eq 'Winterfell Household') { $starkDn } else { $houseDn }
    if (@($found | Where-Object { $_.DistinguishedName -ieq $dn }).Count -eq 1) {
        $current = Get-ADGroup -Identity $dn -Server $server -Properties member -ErrorAction Stop
        if ($current.GroupScope -ne 'Global' -or $current.GroupCategory -ne 'Security' -or
            $current.SamAccountName -ine $name) {
            throw 'An existing target group has unexpected configuration.'
        }
        foreach ($memberDn in @($current.member)) {
            if ($memberDn -ine $expectedChild) {
                throw 'An existing target group contains an unrelated member.'
            }
        }
    }
}

$created = @()
if (@($found | Where-Object { $_.DistinguishedName -ieq $houseDn }).Count -eq 0) {
    New-ADGroup -Server $server -Name 'Winterfell Household' -SamAccountName 'Winterfell Household' -GroupScope Global -GroupCategory Security -Path $parent -ManagedBy $eddard.DistinguishedName -ErrorAction Stop
    $created += 'Winterfell Household'
}
if (@($found | Where-Object { $_.DistinguishedName -ieq $loyalDn }).Count -eq 0) {
    New-ADGroup -Server $server -Name 'North Loyalists' -SamAccountName 'North Loyalists' -GroupScope Global -GroupCategory Security -Path $parent -ManagedBy $eddard.DistinguishedName -ErrorAction Stop
    $created += 'North Loyalists'
}

$house = Get-ADGroup -Identity $houseDn -Server $server -Properties member -ErrorAction Stop
$loyal = Get-ADGroup -Identity $loyalDn -Server $server -Properties member -ErrorAction Stop
if (@($house.member) -notcontains $stark.DistinguishedName) {
    Add-ADGroupMember -Server $server -Identity $houseDn -Members $starkDn -ErrorAction Stop
}
if (@($loyal.member) -notcontains $houseDn) {
    Add-ADGroupMember -Server $server -Identity $loyalDn -Members $houseDn -ErrorAction Stop
}

$house = Get-ADGroup -Identity $houseDn -Server $server -Properties member -ErrorAction Stop
$loyal = Get-ADGroup -Identity $loyalDn -Server $server -Properties member -ErrorAction Stop
if (@($house.member) -notcontains $stark.DistinguishedName -or
    @($loyal.member) -notcontains $house.DistinguishedName -or
    $house.GroupScope -ne 'Global' -or $loyal.GroupScope -ne 'Global' -or
    $house.GroupCategory -ne 'Security' -or $loyal.GroupCategory -ne 'Security') {
    throw 'Nested-group postcondition failed; no success reported.'
}

[ordered]@{
    Objective = '09'
    Status = 'NestedGroupsVerified'
    Domain = 'north.sevenkingdoms.local'
    User = 'rickon.stark'
    DirectGroup = 'Stark'
    FirstParent = 'Winterfell Household'
    SecondParent = 'North Loyalists'
    Created = $created
    MemberChainVerified = $true
    AccessControl = 'Unchanged'
} | ConvertTo-Json -Depth 3
