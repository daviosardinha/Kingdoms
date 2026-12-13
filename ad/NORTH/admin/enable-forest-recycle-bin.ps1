# NORTH Objective 14. Forest-root AD Recycle Bin activation.
# Operator-approved, irreversible, affects all domains in sevenkingdoms.local.
# Run only on KINGSLANDING using an Enterprise Admin security token.
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$rootName = 'sevenkingdoms.local'
$rootDn = 'DC=sevenkingdoms,DC=local'
$stage = 'GuestIdentity'

function Write-Result([string]$status, [string]$step) {
    [ordered]@{
        Objective = '14'
        Feature = 'Recycle Bin Feature'
        Forest = $rootName
        Status = $status
        Stage = $step
    } | ConvertTo-Json -Compress
}

try {
    if (-not $Apply) { throw 'Explicit -Apply required' }
    $cs = Get-CimInstance Win32_ComputerSystem
    if ($env:COMPUTERNAME -ine 'KINGSLANDING' -or
        $cs.Domain -ine $rootName -or
        -not $cs.PartOfDomain -or $cs.DomainRole -notin @(4,5)) {
        throw 'Unexpected guest identity'
    }

    $stage = 'ForestIdentity'
    Import-Module ActiveDirectory -ErrorAction Stop
    $dse = Get-ADRootDSE -Server localhost
    $forest = Get-ADForest -Server localhost
    if ($dse.defaultNamingContext -ine $rootDn -or
        $forest.RootDomain -ine $rootName) {
        throw 'Unexpected forest identity'
    }

    $stage = 'FeatureRead'
    $feature = Get-ADOptionalFeature -Identity 'Recycle Bin Feature' -Server localhost
    if (@($feature.EnabledScopes | Where-Object { $_ }).Count -gt 0) {
        Write-Result 'AlreadyEnabled' 'Complete'
        return
    }

    # Microsoft requires an Enterprise Admin token for this irreversible
    # forest-scoped change. Never try another account or elevate implicitly.
    $stage = 'EnterpriseAdminToken'
    $rootDomain = Get-ADDomain -Identity $rootName -Server localhost
    $enterpriseAdminSid = $rootDomain.DomainSID.Value + '-519'
    $tokenSids = @([Security.Principal.WindowsIdentity]::GetCurrent().Groups |
        ForEach-Object { $_.Value })
    if ($enterpriseAdminSid -notin $tokenSids) {
        Write-Result 'BlockedEnterpriseAdmin' $stage
        return
    }

    $stage = 'EnableFeature'
    Enable-ADOptionalFeature -Identity 'Recycle Bin Feature' -Scope ForestOrConfigurationSet -Target $rootName -Server localhost -Confirm:$false -ErrorAction Stop

    $stage = 'VerifyFeature'
    $updated = Get-ADOptionalFeature -Identity 'Recycle Bin Feature' -Server localhost
    if (@($updated.EnabledScopes | Where-Object { $_ }).Count -eq 0) {
        throw 'Feature activation not yet visible'
    }
    Write-Result 'Enabled' 'Complete'
} catch {
    # Never print raw directory errors or administrative tokens.
    Write-Result 'Failed' $stage
}
