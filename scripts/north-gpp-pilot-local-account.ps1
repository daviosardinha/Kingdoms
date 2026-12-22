[CmdletBinding()]
param(
    [ValidateSet('install','validate','remove')][string]$Action = 'validate',
    [Parameter(Mandatory=$true)][string]$Password
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false
$account = 'north_gpp_lab'
$owner = 'KINGDOMS-NORTH-GPP-PILOT-v1 (synthetic training local account)'
$machine = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if ($env:COMPUTERNAME -ine 'CASTELBLACK' -or
    -not $machine.PartOfDomain -or
    $machine.Domain -ine 'north.sevenkingdoms.local') {
    throw 'NORTH_GPP=WRONG_TARGET: this fixture is limited to CASTELBLACK in NORTH'
}

$user = Get-LocalUser -Name $account -ErrorAction SilentlyContinue
if ($user -and $user.Description -cne $owner) {
    throw 'NORTH_GPP=COLLISION: refusing to modify an unowned local account'
}

if ($Action -eq 'remove') {
    if ($user) {
        Remove-LocalUser -Name $account -ErrorAction Stop
        $Ansible.Changed = $true
    }
    Write-Output 'NORTH_GPP_CASTELBLACK_REMOVED=PASS'
    return
}

if ($Action -eq 'install' -and -not $user) {
    $secret = ConvertTo-SecureString -String $Password -AsPlainText -Force
    New-LocalUser -Name $account -Password $secret -Description $owner -PasswordNeverExpires -AccountNeverExpires -ErrorAction Stop | Out-Null
    $Ansible.Changed = $true
}

$user = Get-LocalUser -Name $account -ErrorAction SilentlyContinue
if (-not $user -or $user.Description -cne $owner -or -not $user.Enabled) {
    throw 'NORTH_GPP=FAIL: dedicated training account missing or disabled'
}

# The fixture is a normal local user, NOT a new administrator.
$administrators = @(Get-LocalGroupMember -Group 'Administrators' -ErrorAction Stop)
if (@($administrators | Where-Object { $_.Name -match ('\\' + [regex]::Escape($account) + '$') }).Count -gt 0) {
    throw 'NORTH_GPP=FAIL: pilot account unexpectedly belongs to Administrators'
}

Write-Output 'NORTH_GPP_CASTELBLACK_ACCOUNT=PASS'
