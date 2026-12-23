[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('apply', 'validate', 'remove')]
    [string]$Action = 'validate'
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false

Import-Module ActiveDirectory -ErrorAction Stop

$domain = 'north.sevenkingdoms.local'
$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'
$dcFqdn = 'winterfell.north.sevenkingdoms.local'
$readerName = 'samwell.tarly'
$computerName = 'WS01'
$computerDn = 'CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local'
$gmsaName = 'gmsa_archive'
$gmsaDn = 'CN=gmsa_archive,CN=Managed Service Accounts,DC=north,DC=sevenkingdoms,DC=local'
$gmsaDnsHostName = 'gmsa_archive.north.sevenkingdoms.local'
$gmsaSpn = 'HTTP/gmsa_archive.north.sevenkingdoms.local'
$gmsaDescription = 'Kingdoms NORTH Phase 05/06 gMSA credential-access fixture; reader=samwell.tarly'
$gmsaPath = 'CN=Managed Service Accounts,DC=north,DC=sevenkingdoms,DC=local'
$leftoverDn = 'CN=NKDemoSvcHosts,CN=Users,DC=north,DC=sevenkingdoms,DC=local'
$leftoverDescription = 'NORTH disabled example: intentionally empty authorization group'
$lapsPropertySetGuid = [Guid]'f3531ec6-6330-4f8e-8d39-7a671fbac605'
$lapsLdapNames = @(
    'msLAPS-Password',
    'msLAPS-PasswordExpirationTime',
    'msLAPS-EncryptedPassword',
    'msLAPS-EncryptedPasswordHistory',
    'msLAPS-EncryptedDSRMPassword',
    'msLAPS-EncryptedDSRMPasswordHistory'
)

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($system.Name -ine 'WINTERFELL' -or
    $system.Domain -ine $domain -or
    $system.DomainRole -lt 4) {
    throw 'NORTH Phase 05/06 LAPS/gMSA directory phase requires WINTERFELL domain controller in north.sevenkingdoms.local.'
}

$adDomain = Get-ADDomain -Identity $domain -Server $dcFqdn -ErrorAction Stop
if ($adDomain.DistinguishedName -ine $domainDn) {
    throw "Unexpected NORTH domain DN: $($adDomain.DistinguishedName)"
}

$reader = Get-ADUser -Identity $readerName -Server $dcFqdn -Properties SID,Enabled -ErrorAction Stop
if (-not $reader.Enabled) {
    throw "Authorized reader '$readerName' is disabled."
}
$readerSid = $reader.SID

function ConvertTo-GuidValue {
    param([Parameter(Mandatory = $true)]$Value)
    if ($Value -is [Guid]) {
        return $Value
    }
    if ($Value -is [byte[]]) {
        return [Guid]::new([byte[]]$Value)
    }
    return [Guid]::Parse([string]$Value)
}

function Get-LapsSchemaInfo {
    $rootDse = Get-ADRootDSE -Server $dcFqdn -ErrorAction Stop
    $schemaNc = $rootDse.schemaNamingContext
    $guidByName = @{}
    $missing = @()
    foreach ($ldapName in $lapsLdapNames) {
        $found = $null
        try {
            $found = Get-ADObject -SearchBase $schemaNc -LDAPFilter "(lDAPDisplayName=$ldapName)" `
                -Properties lDAPDisplayName,schemaIDGUID -Server $dcFqdn -ErrorAction Stop |
                Select-Object -First 1
        } catch {
            $found = $null
        }
        if ($null -eq $found) {
            $missing += $ldapName
            continue
        }
        $guidByName[$ldapName] = ConvertTo-GuidValue -Value $found.schemaIDGUID
    }

    $extendedRightOk = $false
    try {
        $ext = Get-ADObject -Identity "CN=ms-LAPS-Encrypted-Password-Attributes,CN=Extended-Rights,$($rootDse.configurationNamingContext)" `
            -Properties rightsGuid,validAccesses -Server $dcFqdn -ErrorAction Stop
        $extendedRightOk = ([string]$ext.rightsGuid -ieq $lapsPropertySetGuid.ToString() -and [int]$ext.validAccesses -eq 48)
    } catch {
        $extendedRightOk = $false
    }

    return [pscustomobject]@{
        Complete = ($missing.Count -eq 0 -and $extendedRightOk)
        Missing = $missing
        ExtendedRight = $extendedRightOk
        GuidByName = $guidByName
    }
}

function Get-ComputerObject {
    return Get-ADComputer -Identity $computerName -Server $dcFqdn -Properties nTSecurityDescriptor,SID -ErrorAction Stop
}

function Test-AceMatchesSpec {
    param(
        [Parameter(Mandatory = $true)]$Ace,
        [Parameter(Mandatory = $true)]$Spec
    )
    return (
        $Ace.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
        $Ace.IdentityReference -is [System.Security.Principal.SecurityIdentifier] -and
        $Ace.IdentityReference.Value -eq $Spec.Identity.Value -and
        $Ace.ActiveDirectoryRights -eq $Spec.Rights -and
        $Ace.ObjectType -eq $Spec.ObjectType -and
        $Ace.InheritanceType -eq [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None -and
        $Ace.InheritedObjectType -eq [Guid]::Empty
    )
}

function New-AceFromSpec {
    param([Parameter(Mandatory = $true)]$Spec)
    return New-Object -TypeName System.DirectoryServices.ActiveDirectoryAccessRule -ArgumentList @(
        $Spec.Identity,
        $Spec.Rights,
        [System.Security.AccessControl.AccessControlType]::Allow,
        $Spec.ObjectType,
        [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None,
        [Guid]::Empty
    )
}

function Get-ExpectedAceSpecs {
    param(
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$ComputerSid,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$UserSid,
        [Parameter(Mandatory = $true)]$SchemaInfo
    )
    $g = $SchemaInfo.GuidByName
    $read = [System.DirectoryServices.ActiveDirectoryRights]::ReadProperty
    $write = [System.DirectoryServices.ActiveDirectoryRights]::WriteProperty
    $extended = [System.DirectoryServices.ActiveDirectoryRights]::ExtendedRight
    $readWrite = [System.DirectoryServices.ActiveDirectoryRights]([int]$read -bor [int]$write)
    $readExtended = [System.DirectoryServices.ActiveDirectoryRights]([int]$read -bor [int]$extended)
    $readWriteExtended = [System.DirectoryServices.ActiveDirectoryRights]([int]$read -bor [int]$write -bor [int]$extended)
    $specs = New-Object System.Collections.ArrayList

    # Native Windows LAPS grants 6 self permissions. AD stores same-principal,
    # same-object-rights as merged masks, so these canonicalize to 3 ACEs.
    foreach ($entry in @(
        @{ Right = $readWrite; Type = $g['msLAPS-PasswordExpirationTime']; Grants = 2 },
        @{ Right = $write; Type = $g['msLAPS-Password']; Grants = 1 },
        @{ Right = $readWriteExtended; Type = $lapsPropertySetGuid; Grants = 3 }
    )) {
        [void]$specs.Add([pscustomobject]@{
            Role = 'self'
            Identity = $ComputerSid
            Rights = $entry.Right
            ObjectType = [Guid]$entry.Type
            LogicalGrantCount = [int]$entry.Grants
        })
    }

    # Native Windows LAPS grants 7 reader permissions; stored as 4 merged ACEs.
    [void]$specs.Add([pscustomobject]@{
        Role = 'reader'
        Identity = $UserSid
        Rights = $read
        ObjectType = [Guid]$g['msLAPS-PasswordExpirationTime']
        LogicalGrantCount = 1
    })
    foreach ($ldapName in @('msLAPS-Password', 'msLAPS-EncryptedPassword', 'msLAPS-EncryptedPasswordHistory')) {
        [void]$specs.Add([pscustomobject]@{
            Role = 'reader'
            Identity = $UserSid
            Rights = $readExtended
            ObjectType = [Guid]$g[$ldapName]
            LogicalGrantCount = 2
        })
    }

    return @($specs)
}

function Get-ComputerLapsDataPresent {
    $obj = Get-ADObject -Identity $computerDn -Server $dcFqdn -Properties $lapsLdapNames -ErrorAction Stop
    return @($lapsLdapNames | Where-Object { $null -ne $obj.$_ -and @($obj.$_).Count -gt 0 })
}

function Get-ExplicitAccessRules {
    param([Parameter(Mandatory = $true)]$SecurityDescriptor)
    return @($SecurityDescriptor.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))
}

function Get-GmsaObject {
    try {
        return Get-ADObject -Identity $gmsaDn -Server $dcFqdn `
            -Properties description,dNSHostName,servicePrincipalName,msDS-GroupMSAMembership,objectClass `
            -ErrorAction Stop
    } catch {
        return $null
    }
}

function ConvertTo-SortedSet {
    param($Values)
    $items = @($Values | Where-Object { $null -ne $_ -and [string]$_ -ne '' } |
        ForEach-Object { ([string]$_).ToLowerInvariant() } | Sort-Object -Unique)
    return ,$items
}

function Test-StringSetEqual {
    param($Actual, $Expected)
    $a = ConvertTo-SortedSet -Values $Actual
    $e = ConvertTo-SortedSet -Values $Expected
    return (($a -join "`n") -ceq ($e -join "`n"))
}

function Get-GmsaAllowedSids {
    param([Parameter(Mandatory = $true)]$Gmsa)
    $raw = $Gmsa.'msDS-GroupMSAMembership'
    if ($null -eq $raw) {
        return @()
    }
    $allowed = @()
    if ($raw -is [System.DirectoryServices.ActiveDirectorySecurity] -or
        $raw -is [System.Security.AccessControl.ObjectSecurity]) {
        $rules = @($raw.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))
        foreach ($rule in $rules) {
            if ($rule.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
                $null -ne $rule.IdentityReference) {
                $allowed += $rule.IdentityReference.Value
            }
        }
        return @($allowed | Sort-Object -Unique)
    }
    if ($raw -is [System.Security.AccessControl.RawSecurityDescriptor]) {
        $sd = $raw
    } else {
        $bytes = [byte[]]$raw
        $sd = [System.Security.AccessControl.RawSecurityDescriptor]::new($bytes, 0)
    }
    if ($null -ne $sd.DiscretionaryAcl) {
        foreach ($ace in $sd.DiscretionaryAcl) {
            if ($ace.AceType -eq [System.Security.AccessControl.AceType]::AccessAllowed -and
                $null -ne $ace.SecurityIdentifier) {
                $allowed += $ace.SecurityIdentifier.Value
            }
        }
    }
    return @($allowed | Sort-Object -Unique)
}

function Test-GmsaAllowedReaderOnly {
    param([Parameter(Mandatory = $true)]$Gmsa)
    $allowed = @(Get-GmsaAllowedSids -Gmsa $Gmsa)
    return ($allowed.Count -eq 1 -and $allowed[0] -eq $readerSid.Value)
}

function Get-LeftoverSvcHostsObject {
    try {
        return Get-ADObject -Identity $leftoverDn -Server $dcFqdn `
            -Properties objectClass,groupType,description,managedBy,member,memberOf -ErrorAction Stop
    } catch {
        return $null
    }
}

function Test-LeftoverSvcHostsOwned {
    param([Parameter(Mandatory = $true)]$Group)
    $memberCount = @($Group.member | Where-Object { $null -ne $_ -and [string]$_ -ne '' }).Count
    $memberOfCount = @($Group.memberOf | Where-Object { $null -ne $_ -and [string]$_ -ne '' }).Count
    $managedByEmpty = ($null -eq $Group.managedBy -or [string]::IsNullOrWhiteSpace([string]$Group.managedBy))
    return (
        (@($Group.objectClass) -contains 'group') -and
        ([int]$Group.groupType -eq -2147483646) -and
        $memberCount -eq 0 -and
        $memberOfCount -eq 0 -and
        $managedByEmpty -and
        ([string]$Group.description -ceq $leftoverDescription)
    )
}

function Remove-LeftoverSvcHostsIfOwned {
    $group = Get-LeftoverSvcHostsObject
    if ($null -eq $group) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=ABSENT'
        return
    }
    if (-not (Test-LeftoverSvcHostsOwned -Group $group)) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=SKIPPED_UNEXPECTED'
        return
    }
    $Ansible.Changed = $true
    if ($Ansible.CheckMode) {
        if ($Action -eq 'remove') {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=WOULD_REMOVE'
        } else {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=WOULD_REMOVE'
        }
        return
    }
    Remove-ADGroup -Identity $leftoverDn -Server $dcFqdn -Confirm:$false -ErrorAction Stop
    if ($null -ne (Get-LeftoverSvcHostsObject)) {
        throw "Leftover group '$leftoverDn' still exists after removal."
    }
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=REMOVED'
}

function Set-GmsaFixture {
    $gmsa = Get-GmsaObject

    if ($Action -eq 'remove') {
        if ($null -eq $gmsa) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=ABSENT'
            return
        }
        if ([string]$gmsa.description -cne $gmsaDescription) {
            throw "Existing gMSA '$gmsaName' does not carry the Kingdoms NORTH fixture ownership description; refusing to remove it."
        }
        if ($gmsa.DistinguishedName -ine $gmsaDn) {
            throw "Existing gMSA '$gmsaName' is not at the expected DN '$gmsaDn'; refusing to remove it."
        }
        $Ansible.Changed = $true
        if ($Ansible.CheckMode) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=WOULD_REMOVE'
            return
        }
        Remove-ADServiceAccount -Identity $gmsaDn -Server $dcFqdn -Confirm:$false -ErrorAction Stop
        if ($null -ne (Get-GmsaObject)) {
            throw "gMSA '$gmsaName' still exists after removal."
        }
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=REMOVED'
        return
    }

    if ($null -eq $gmsa) {
        if ($Action -eq 'validate') {
            throw "NORTH Phase 05/06 gMSA '$gmsaName' is absent."
        }
        $Ansible.Changed = $true
        if ($Ansible.CheckMode) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=WOULD_CREATE'
            return
        }
        New-ADServiceAccount -Name $gmsaName -DNSHostName $gmsaDnsHostName `
            -ServicePrincipalNames @($gmsaSpn) -Description $gmsaDescription `
            -Path $gmsaPath -PrincipalsAllowedToRetrieveManagedPassword @($reader.DistinguishedName) `
            -Server $dcFqdn -Enabled $true -ErrorAction Stop
        $gmsa = Get-GmsaObject
        if ($null -eq $gmsa) {
            throw "gMSA '$gmsaName' was not created."
        }
        if ([string]$gmsa.description -cne $gmsaDescription -or $gmsa.DistinguishedName -ine $gmsaDn) {
            throw "Newly created gMSA '$gmsaName' does not have the expected ownership description/DN."
        }
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=CREATED'
        return
    }

    if ([string]$gmsa.description -cne $gmsaDescription) {
        throw "Existing gMSA '$gmsaName' does not carry the Kingdoms NORTH fixture ownership description; refusing to modify it."
    }
    if ($gmsa.DistinguishedName -ine $gmsaDn) {
        throw "Existing gMSA '$gmsaName' is not at the expected DN '$gmsaDn'; refusing to modify it."
    }

    $dnsOk = ([string]$gmsa.dNSHostName -ieq $gmsaDnsHostName)
    $spnOk = Test-StringSetEqual -Actual $gmsa.servicePrincipalName -Expected @($gmsaSpn)
    $readerOk = Test-GmsaAllowedReaderOnly -Gmsa $gmsa

    if ($Action -eq 'validate') {
        if (-not ($dnsOk -and $spnOk -and $readerOk)) {
            throw "NORTH Phase 05/06 gMSA '$gmsaName' is malformed: dnsOk=$dnsOk; spnOk=$spnOk; readerOnly=$readerOk."
        }
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=PRESENT'
        return
    }

    $gmsaChanged = $false
    if (-not ($dnsOk -and $spnOk -and $readerOk)) {
        $gmsaChanged = $true
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            Set-ADServiceAccount -Identity $gmsaName -Server $dcFqdn `
                -DNSHostName $gmsaDnsHostName -ServicePrincipalNames @($gmsaSpn) `
                -PrincipalsAllowedToRetrieveManagedPassword @($reader.DistinguishedName) `
                -ErrorAction Stop
            $gmsa = Get-GmsaObject
            if (-not (([string]$gmsa.dNSHostName -ieq $gmsaDnsHostName) -and
                (Test-StringSetEqual -Actual $gmsa.servicePrincipalName -Expected @($gmsaSpn)) -and
                (Test-GmsaAllowedReaderOnly -Gmsa $gmsa))) {
                throw "gMSA '$gmsaName' did not converge to the expected fixture settings."
            }
        }
    }
    if ($Ansible.CheckMode -and $gmsaChanged) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=WOULD_UPDATE'
    } elseif ($gmsaChanged) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=UPDATED'
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_GMSA=PRESENT'
    }
}

function Assert-NoUnexpectedLapsAces {
    param(
        [Parameter(Mandatory = $true)]$Access,
        [Parameter(Mandatory = $true)]$Specs,
        [Parameter(Mandatory = $true)]$SchemaInfo,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$ComputerSid,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$ReaderSid,
        [string]$Context = 'WS01 LAPS ACL'
    )
    $lapsObjectTypes = @($SchemaInfo.GuidByName.Values) + @([Guid]$lapsPropertySetGuid)
    foreach ($ace in $Access) {
        if ($ace.InheritanceType -ne [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None) {
            continue
        }
        if ($ace.ObjectType -notin $lapsObjectTypes) {
            continue
        }
        if ($ace.IdentityReference -isnot [System.Security.Principal.SecurityIdentifier]) {
            continue
        }
        $sid = $ace.IdentityReference.Value
        if ($sid -in @($ComputerSid.Value, $ReaderSid.Value)) {
            $matched = @($Specs | Where-Object { Test-AceMatchesSpec -Ace $ace -Spec $_ })
            if ($matched.Count -ne 1) {
                throw "$Context has an unexpected fixture-scoped ACE: identity=$sid access=$($ace.AccessControlType) rights=$($ace.ActiveDirectoryRights) objectType=$($ace.ObjectType)."
            }
        } elseif ($ace.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow) {
            throw "$Context has an unexpected non-fixture ACE for LAPS objectType $($ace.ObjectType): $sid."
        }
    }
}

function Assert-ComputerAclComplete {
    param(
        [Parameter(Mandatory = $true)]$Access,
        [Parameter(Mandatory = $true)]$Specs,
        [Parameter(Mandatory = $true)]$SchemaInfo,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$ComputerSid,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$ReaderSid,
        [string]$ErrorPrefix = 'WS01 LAPS ACL'
    )
    foreach ($spec in $Specs) {
        $found = @($Access | Where-Object { Test-AceMatchesSpec -Ace $_ -Spec $spec })
        if ($found.Count -ne 1) {
            throw "$ErrorPrefix is missing or duplicated for role=$($spec.Role) rights=$($spec.Rights) objectType=$($spec.ObjectType) identity=$($spec.Identity.Value); found=$($found.Count)."
        }
    }
    Assert-NoUnexpectedLapsAces -Access $Access -Specs $Specs -SchemaInfo $SchemaInfo `
        -ComputerSid $ComputerSid -ReaderSid $ReaderSid -Context $ErrorPrefix
}

function Get-LapsAclCounts {
    param([Parameter(Mandatory = $true)]$Specs)
    $self = @($Specs | Where-Object { $_.Role -eq 'self' })
    $reader = @($Specs | Where-Object { $_.Role -eq 'reader' })
    return [pscustomobject]@{
        SelfGrants = [int](($self | Measure-Object -Property LogicalGrantCount -Sum).Sum)
        ReaderGrants = [int](($reader | Measure-Object -Property LogicalGrantCount -Sum).Sum)
        SelfStoredAces = $self.Count
        ReaderStoredAces = $reader.Count
    }
}

function Write-LapsAclCounts {
    param([Parameter(Mandatory = $true)]$Specs)
    $counts = Get-LapsAclCounts -Specs $Specs
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_ACL_SELF_GRANTS=$($counts.SelfGrants)"
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_ACL_READER_GRANTS=$($counts.ReaderGrants)"
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_ACL_SELF_STORED_ACE_COUNT=$($counts.SelfStoredAces)"
    Write-Output "NORTH_PHASE05_06_LAPS_GMSA_ACL_READER_STORED_ACE_COUNT=$($counts.ReaderStoredAces)"
}

function Set-ComputerAclFixture {
    $schemaInfo = Get-LapsSchemaInfo
    if ($schemaInfo.Missing.Count -ne 0) {
        if ($Action -eq 'remove') {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=SKIPPED_SCHEMA_ABSENT'
            return
        }
        throw "NORTH LAPS schema attributes are absent or incomplete (missing: $($schemaInfo.Missing -join ',')). Apply the schema phase first."
    }

    $computer = Get-ComputerObject
    if ($computer.DistinguishedName -ine $computerDn) {
        throw "Unexpected WS01 DN: $($computer.DistinguishedName)"
    }
    $computerSid = [System.Security.Principal.SecurityIdentifier]$computer.SID.Value
    $specs = Get-ExpectedAceSpecs -ComputerSid $computerSid -UserSid $readerSid -SchemaInfo $schemaInfo
    $securityDescriptor = $computer.nTSecurityDescriptor
    $access = @(Get-ExplicitAccessRules -SecurityDescriptor $securityDescriptor)

    if ($Action -eq 'validate') {
        Assert-ComputerAclComplete -Access $access -Specs $specs -SchemaInfo $schemaInfo `
            -ComputerSid $computerSid -ReaderSid $readerSid
        Write-LapsAclCounts -Specs $specs
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=PASS'
        return
    }

    if ($Action -eq 'apply') {
        Assert-NoUnexpectedLapsAces -Access $access -Specs $specs -SchemaInfo $schemaInfo `
            -ComputerSid $computerSid -ReaderSid $readerSid
        $aclChanged = $false
        foreach ($spec in $specs) {
            $found = @($access | Where-Object { Test-AceMatchesSpec -Ace $_ -Spec $spec })
            if ($found.Count -eq 0) {
                $securityDescriptor.AddAccessRule((New-AceFromSpec -Spec $spec))
                $aclChanged = $true
            } elseif ($found.Count -gt 1) {
                throw "WS01 already has duplicate ACEs for role=$($spec.Role) rights=$($spec.Rights) objectType=$($spec.ObjectType); refusing to modify."
            }
        }
        if ($aclChanged) {
            $Ansible.Changed = $true
            if (-not $Ansible.CheckMode) {
                Set-ADObject -Identity $computerDn -Replace @{ nTSecurityDescriptor = $securityDescriptor } -Server $dcFqdn -ErrorAction Stop
            }
        }
        if ($Ansible.CheckMode) {
            if ($aclChanged) {
                Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=WOULD_APPLY'
            } else {
                Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=PRESENT'
            }
            Write-LapsAclCounts -Specs $specs
            return
        }

        $verify = Get-ComputerObject
        $verifyAccess = @(Get-ExplicitAccessRules -SecurityDescriptor $verify.nTSecurityDescriptor)
        Assert-ComputerAclComplete -Access $verifyAccess -Specs $specs -SchemaInfo $schemaInfo `
            -ComputerSid $computerSid -ReaderSid $readerSid -ErrorPrefix 'WS01 LAPS ACL did not converge'
        if ($aclChanged) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=APPLIED'
        } else {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=PRESENT'
        }
        Write-LapsAclCounts -Specs $specs
        return
    }

    # remove
    $aclChanged = $false
    $fixtureAclPresent = $false
    $matchedAces = New-Object System.Collections.ArrayList
    foreach ($spec in $specs) {
        $matches = @($access | Where-Object { Test-AceMatchesSpec -Ace $_ -Spec $spec })
        foreach ($match in $matches) {
            $fixtureAclPresent = $true
            [void]$matchedAces.Add($match)
        }
    }

    $presentLapsData = @(Get-ComputerLapsDataPresent)
    if ($fixtureAclPresent) {
        if ($presentLapsData.Count -gt 0) {
            $Ansible.Changed = $true
            if ($Ansible.CheckMode) {
                Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WS01_LAPS_VALUES=WOULD_CLEAR'
            } else {
                Set-ADObject -Identity $computerDn -Clear $presentLapsData -Server $dcFqdn -ErrorAction Stop
                $leftLapsData = @(Get-ComputerLapsDataPresent)
                if ($leftLapsData.Count -ne 0) {
                    throw "WS01 LAPS AD attributes remained after removal: $($leftLapsData -join ',')."
                }
                Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WS01_LAPS_VALUES=CLEARED'
            }
        } else {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WS01_LAPS_VALUES=ABSENT'
        }
    } elseif ($presentLapsData.Count -gt 0) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WS01_LAPS_VALUES=SKIPPED_UNOWNED'
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_WS01_LAPS_VALUES=ABSENT'
    }

    foreach ($match in $matchedAces) {
        $securityDescriptor.RemoveAccessRuleSpecific($match)
        $aclChanged = $true
    }
    if ($aclChanged) {
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            Set-ADObject -Identity $computerDn -Replace @{ nTSecurityDescriptor = $securityDescriptor } -Server $dcFqdn -ErrorAction Stop
        }
    }
    if ($Ansible.CheckMode) {
        if ($aclChanged) {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=WOULD_REMOVE'
        } else {
            Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=ABSENT'
        }
        return
    }
    $verify = Get-ComputerObject
    $verifyAccess = @(Get-ExplicitAccessRules -SecurityDescriptor $verify.nTSecurityDescriptor)
    foreach ($spec in $specs) {
        $left = @($verifyAccess | Where-Object { Test-AceMatchesSpec -Ace $_ -Spec $spec })
        if ($left.Count -ne 0) {
            throw "WS01 LAPS ACL ACE remained after removal for role=$($spec.Role) objectType=$($spec.ObjectType); found=$($left.Count)."
        }
    }
    if ($aclChanged) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=REMOVED'
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_ACL=ABSENT'
    }
}

Set-GmsaFixture
Set-ComputerAclFixture

if ($Action -eq 'validate') {
    $leftover = Get-LeftoverSvcHostsObject
    if ($null -eq $leftover) {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=ABSENT'
    } elseif (Test-LeftoverSvcHostsOwned -Group $leftover) {
        throw "Approved empty leftover group '$leftoverDn' is still present."
    } else {
        Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_NKDEMOSVCHOSTS=PRESENT_UNEXPECTED'
    }
} else {
    Remove-LeftoverSvcHostsIfOwned
}

if ($Action -eq 'remove') {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_DIRECTORY_REMOVE=PASS'
} else {
    Write-Output 'NORTH_PHASE05_06_LAPS_GMSA_DIRECTORY=PASS'
}
