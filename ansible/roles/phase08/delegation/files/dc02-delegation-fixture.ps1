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
$ws01Name = 'WS01'
$ws01Dn = 'CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local'
$ws01Marker = 'Kingdoms NORTH Phase 08 delegation fixture; unconstrained=WS01'
$targetName = 'WINTERFELL'
$targetDn = 'CN=WINTERFELL,OU=Domain Controllers,DC=north,DC=sevenkingdoms,DC=local'
$targetMarker = 'Kingdoms NORTH Phase 08 delegation fixture; rbcd-writer=arya.stark'
$principalName = 'arya.stark'
$principalDn = 'CN=arya.stark,CN=Users,DC=north,DC=sevenkingdoms,DC=local'
$rbcdGuid = [Guid]'3f78c3e5-f79a-46bd-a0b8-9d18116ddc79'
$trustedForDelegationBit = 0x80000

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($system.Name -ine 'WINTERFELL' -or
    $system.Domain -ine $domain -or
    $system.DomainRole -lt 4) {
    throw 'NORTH Phase 08 delegation fixture requires WINTERFELL domain controller in north.sevenkingdoms.local.'
}

$adDomain = Get-ADDomain -Identity $domain -Server $dcFqdn -ErrorAction Stop
if ($adDomain.DistinguishedName -ine $domainDn) {
    throw "Unexpected NORTH domain DN: $($adDomain.DistinguishedName)"
}

$principal = Get-ADUser -Identity $principalName -Server $dcFqdn `
    -Properties DistinguishedName,Enabled,SID -ErrorAction Stop
if ($principal.DistinguishedName -ine $principalDn) {
    throw "Unexpected RBCD fixture principal DN: $($principal.DistinguishedName)"
}
if (-not $principal.Enabled) {
    throw "RBCD fixture principal '$principalName' is disabled."
}
$principalSid = [System.Security.Principal.SecurityIdentifier]$principal.SID.Value

function Get-RbcdSchemaGuid {
    $root = Get-ADRootDSE -Server $dcFqdn -ErrorAction Stop
    $schemaAttr = Get-ADObject -SearchBase $root.schemaNamingContext `
        -LDAPFilter '(lDAPDisplayName=msDS-AllowedToActOnBehalfOfOtherIdentity)' `
        -Properties lDAPDisplayName,schemaIDGUID -Server $dcFqdn -ErrorAction Stop
    if ($null -eq $schemaAttr) {
        throw 'RBCD schema attribute msDS-AllowedToActOnBehalfOfOtherIdentity was not found.'
    }
    $schemaGuid = [Guid]::new([byte[]]$schemaAttr.schemaIDGUID)
    if ($schemaGuid -ne $rbcdGuid) {
        throw "Unexpected msDS-AllowedToActOnBehalfOfOtherIdentity schemaIDGUID: $($schemaGuid.ToString('D'))"
    }
}

function Get-Ws01Computer {
    $computer = Get-ADComputer -Identity $ws01Name -Server $dcFqdn `
        -Properties DistinguishedName,Description,userAccountControl,TrustedForDelegation,TrustedToAuthForDelegation `
        -ErrorAction Stop
    if ($computer.DistinguishedName -ine $ws01Dn) {
        throw "Unexpected WS01 DN: $($computer.DistinguishedName)"
    }
    return $computer
}

function Get-TargetComputer {
    $computer = Get-ADComputer -Identity $targetName -Server $dcFqdn `
        -Properties DistinguishedName,Description,nTSecurityDescriptor -ErrorAction Stop
    if ($computer.DistinguishedName -ine $targetDn) {
        throw "Unexpected RBCD target DN: $($computer.DistinguishedName)"
    }
    return $computer
}

function Get-ExplicitAccessRules {
    param([Parameter(Mandatory = $true)]$SecurityDescriptor)
    return @($SecurityDescriptor.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))
}

function Get-PrincipalExplicitAces {
    param(
        [Parameter(Mandatory = $true)]$Access,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$Sid
    )
    return @($Access | Where-Object {
        $_.IdentityReference -is [System.Security.Principal.SecurityIdentifier] -and
        $_.IdentityReference.Value -eq $Sid.Value
    })
}

function Test-RbcdAceMatches {
    param(
        [Parameter(Mandatory = $true)]$Ace,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$Sid
    )
    return (
        $Ace.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
        $Ace.IdentityReference -is [System.Security.Principal.SecurityIdentifier] -and
        $Ace.IdentityReference.Value -eq $Sid.Value -and
        $Ace.ActiveDirectoryRights -eq [System.DirectoryServices.ActiveDirectoryRights]::WriteProperty -and
        $Ace.ObjectType -eq $rbcdGuid -and
        $Ace.InheritanceType -eq [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None -and
        $Ace.InheritedObjectType -eq [Guid]::Empty
    )
}

function New-RbcdAce {
    param([Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$Sid)
    return New-Object -TypeName System.DirectoryServices.ActiveDirectoryAccessRule -ArgumentList @(
        $Sid,
        [System.DirectoryServices.ActiveDirectoryRights]::WriteProperty,
        [System.Security.AccessControl.AccessControlType]::Allow,
        $rbcdGuid,
        [System.DirectoryServices.ActiveDirectorySecurityInheritance]::None,
        [Guid]::Empty
    )
}

function Test-Ws01Unconstrained {
    param([Parameter(Mandatory = $true)]$Computer)
    $bitSet = (([int]$Computer.userAccountControl -band $trustedForDelegationBit) -ne 0)
    if ([bool]$Computer.TrustedForDelegation -ne $bitSet) {
        throw 'WS01 TrustedForDelegation property disagrees with its userAccountControl bit.'
    }
    return $bitSet
}

function Write-DelegationMetadata {
    Write-Output "NORTH_PHASE08_DELEGATION_WS01_DN=$ws01Dn"
    Write-Output "NORTH_PHASE08_DELEGATION_RBCD_PRINCIPAL=$principalName"
    Write-Output "NORTH_PHASE08_DELEGATION_RBCD_ATTRIBUTE_GUID=$($rbcdGuid.ToString('D'))"
    Write-Output ('NORTH_PHASE08_DELEGATION_TARGET=' + $targetName + '$')
}

function Invoke-Ws01UnconstrainedFixture {
    $computer = Get-Ws01Computer
    $marker = [string]$computer.Description
    $flag = Test-Ws01Unconstrained -Computer $computer

    if ($Action -eq 'validate') {
        if ($marker -cne $ws01Marker) {
            throw "WS01 does not carry the Kingdoms NORTH Phase 08 unconstrained delegation ownership description; refusing to validate."
        }
        if (-not $flag) {
            throw 'WS01 TrustedForDelegation is not set for the NORTH Phase 08 unconstrained delegation fixture.'
        }
        Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=PRESENT'
        return
    }

    if ($Action -eq 'apply') {
        if ($marker -cne '' -and $marker -cne $ws01Marker) {
            throw 'WS01 carries an unexpected description; refusing to modify it for the NORTH Phase 08 delegation fixture.'
        }
        if ($marker -cne $ws01Marker -and $flag) {
            throw 'WS01 already has unconstrained delegation without the fixture ownership description; refusing to modify it.'
        }

        $changed = $false
        if ($marker -cne $ws01Marker) {
            $changed = $true
            if (-not $Ansible.CheckMode) {
                Set-ADObject -Identity $ws01Dn -Replace @{ description = $ws01Marker } -Server $dcFqdn -ErrorAction Stop
            }
        }
        if (-not $flag) {
            $changed = $true
            if (-not $Ansible.CheckMode) {
                Set-ADComputer -Identity $ws01Name -TrustedForDelegation $true -Server $dcFqdn -ErrorAction Stop
            }
        }
        if ($changed) {
            $Ansible.Changed = $true
        }
        if ($Ansible.CheckMode) {
            if ($changed) {
                Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=WOULD_APPLY'
            } else {
                Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=PRESENT'
            }
            return
        }

        $verify = Get-Ws01Computer
        if ([string]$verify.Description -cne $ws01Marker -or -not (Test-Ws01Unconstrained -Computer $verify)) {
            throw 'WS01 did not converge to the NORTH Phase 08 unconstrained delegation fixture state.'
        }
        if ($changed) {
            Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=APPLIED'
        } else {
            Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=PRESENT'
        }
        return
    }

    # remove
    if ($marker -ceq '') {
        if ($flag) {
            throw 'WS01 has unconstrained delegation without the fixture ownership description; refusing to remove it.'
        }
        Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=ABSENT'
        return
    }
    if ($marker -cne $ws01Marker) {
        throw 'WS01 does not carry the Kingdoms NORTH Phase 08 unconstrained delegation ownership description; refusing to remove it.'
    }

    $changed = $false
    if ($flag) {
        $changed = $true
        if (-not $Ansible.CheckMode) {
            Set-ADComputer -Identity $ws01Name -TrustedForDelegation $false -Server $dcFqdn -ErrorAction Stop
        }
    }
    $changed = $true
    if (-not $Ansible.CheckMode) {
        Set-ADObject -Identity $ws01Dn -Clear description -Server $dcFqdn -ErrorAction Stop
        $verify = Get-Ws01Computer
        if (Test-Ws01Unconstrained -Computer $verify) {
            throw 'WS01 TrustedForDelegation remained set after fixture removal.'
        }
        if (-not [string]::IsNullOrEmpty([string]$verify.Description)) {
            throw 'WS01 description remained set after fixture removal.'
        }
    }
    $Ansible.Changed = $true
    if ($Ansible.CheckMode) {
        Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=WOULD_REMOVE'
    } else {
        Write-Output 'NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=REMOVED'
    }
}

function Invoke-RbcdFixture {
    Get-RbcdSchemaGuid

    $target = Get-TargetComputer
    $marker = [string]$target.Description
    $securityDescriptor = $target.nTSecurityDescriptor
    $access = @(Get-ExplicitAccessRules -SecurityDescriptor $securityDescriptor)
    $principalAces = @(Get-PrincipalExplicitAces -Access $access -Sid $principalSid)
    $matchingAces = @($principalAces | Where-Object { Test-RbcdAceMatches -Ace $_ -Sid $principalSid })
    $unexpectedAces = @($principalAces | Where-Object { -not (Test-RbcdAceMatches -Ace $_ -Sid $principalSid) })

    if ($Action -eq 'validate') {
        if ($marker -cne $targetMarker) {
            throw 'WINTERFELL does not carry the Kingdoms NORTH Phase 08 RBCD fixture ownership description; refusing to validate.'
        }
        if ($unexpectedAces.Count -ne 0 -or $matchingAces.Count -ne 1) {
            throw "WINTERFELL RBCD fixture ACE state is unexpected: matching=$($matchingAces.Count); unexpected=$($unexpectedAces.Count)."
        }
        Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=PRESENT'
        return
    }

    if ($Action -eq 'apply') {
        if ($marker -cne '' -and $marker -cne $targetMarker) {
            throw 'WINTERFELL carries an unexpected description; refusing to modify it for the NORTH Phase 08 delegation fixture.'
        }
        if ($marker -cne $targetMarker -and $principalAces.Count -ne 0) {
            throw "WINTERFELL already has explicit ACEs for '$principalName' without the fixture ownership description; refusing to modify it."
        }
        if ($unexpectedAces.Count -ne 0 -or $matchingAces.Count -gt 1) {
            throw "WINTERFELL has unexpected or duplicate '$principalName' ACEs; refusing to modify it."
        }

        $aclChanged = $false
        if ($matchingAces.Count -eq 0) {
            $securityDescriptor.AddAccessRule((New-RbcdAce -Sid $principalSid))
            $aclChanged = $true
        }
        $markerChanged = ($marker -cne $targetMarker)

        if ($markerChanged) {
            $Ansible.Changed = $true
            if (-not $Ansible.CheckMode) {
                Set-ADObject -Identity $targetDn -Replace @{ description = $targetMarker } -Server $dcFqdn -ErrorAction Stop
            }
        }
        if ($aclChanged) {
            $Ansible.Changed = $true
            if (-not $Ansible.CheckMode) {
                Set-ADObject -Identity $targetDn -Replace @{ nTSecurityDescriptor = $securityDescriptor } -Server $dcFqdn -ErrorAction Stop
            }
        }
        if ($Ansible.CheckMode) {
            if ($aclChanged -or $markerChanged) {
                Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=WOULD_APPLY'
            } else {
                Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=PRESENT'
            }
            return
        }

        $verifyTarget = Get-TargetComputer
        $verifyAccess = @(Get-ExplicitAccessRules -SecurityDescriptor $verifyTarget.nTSecurityDescriptor)
        $verifyPrincipalAces = @(Get-PrincipalExplicitAces -Access $verifyAccess -Sid $principalSid)
        $verifyMatching = @($verifyPrincipalAces | Where-Object { Test-RbcdAceMatches -Ace $_ -Sid $principalSid })
        $verifyUnexpected = @($verifyPrincipalAces | Where-Object { -not (Test-RbcdAceMatches -Ace $_ -Sid $principalSid) })
        if ([string]$verifyTarget.Description -cne $targetMarker -or
            $verifyUnexpected.Count -ne 0 -or $verifyMatching.Count -ne 1) {
            throw 'WINTERFELL did not converge to the NORTH Phase 08 RBCD fixture state.'
        }
        if ($aclChanged -or $markerChanged) {
            Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=APPLIED'
        } else {
            Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=PRESENT'
        }
        return
    }

    # remove
    if ($marker -ceq '') {
        if ($principalAces.Count -ne 0) {
            throw "WINTERFELL has explicit ACEs for '$principalName' without the fixture ownership description; refusing to remove them."
        }
        Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=ABSENT'
        return
    }
    if ($marker -cne $targetMarker) {
        throw 'WINTERFELL does not carry the Kingdoms NORTH Phase 08 RBCD fixture ownership description; refusing to remove it.'
    }
    if ($unexpectedAces.Count -ne 0 -or $matchingAces.Count -gt 1) {
        throw "WINTERFELL has unexpected or duplicate '$principalName' ACEs; refusing to remove them."
    }

    $aclChanged = $false
    foreach ($match in $matchingAces) {
        $securityDescriptor.RemoveAccessRuleSpecific($match)
        $aclChanged = $true
    }
    if ($aclChanged) {
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            Set-ADObject -Identity $targetDn -Replace @{ nTSecurityDescriptor = $securityDescriptor } -Server $dcFqdn -ErrorAction Stop
        }
    }
    $Ansible.Changed = $true
    if (-not $Ansible.CheckMode) {
        Set-ADObject -Identity $targetDn -Clear description -Server $dcFqdn -ErrorAction Stop
        $verifyTarget = Get-TargetComputer
        $verifyAccess = @(Get-ExplicitAccessRules -SecurityDescriptor $verifyTarget.nTSecurityDescriptor)
        $verifyPrincipalAces = @(Get-PrincipalExplicitAces -Access $verifyAccess -Sid $principalSid)
        $verifyMatching = @($verifyPrincipalAces | Where-Object { Test-RbcdAceMatches -Ace $_ -Sid $principalSid })
        if (-not [string]::IsNullOrEmpty([string]$verifyTarget.Description) -or
            $verifyPrincipalAces.Count -ne 0 -or $verifyMatching.Count -ne 0) {
            throw 'WINTERFELL RBCD fixture state remained after removal.'
        }
    }
    if ($Ansible.CheckMode) {
        Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=WOULD_REMOVE'
    } else {
        Write-Output 'NORTH_PHASE08_DELEGATION_RBCD_ACL=REMOVED'
    }
}

Invoke-Ws01UnconstrainedFixture
Invoke-RbcdFixture
Write-DelegationMetadata

if ($Action -eq 'remove') {
    Write-Output 'NORTH_PHASE08_DELEGATION_REMOVE=PASS'
} else {
    Write-Output 'NORTH_PHASE08_DELEGATION=PASS'
}
