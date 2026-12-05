# Run only from NORTH\rickon.stark's genuine Medium-integrity RDP desktop.
# This source is staged by Kali but executes under the actual RDP user's token.
param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[a-f0-9]{24}$')]
    [string]$Nonce
)
$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
$machine = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'WS01' -or
    -not $machine.PartOfDomain -or
    $machine.Domain -ine 'north.sevenkingdoms.local') {
    throw 'NORTH Topic 19 RDP proof is restricted to NORTH WS01'
}
if ($identity.Name -ine 'NORTH\rickon.stark' -or
    $identity.IsSystem -or
    $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'RDP proof did not execute as non-admin Rickon'
}
$groups = (& "$env:windir\System32\whoami.exe" /groups | Out-String)
if ($LASTEXITCODE -ne 0 -or $groups -notmatch 'S-1-16-8192' -or
    $groups -match 'S-1-16-12288') {
    throw 'RDP proof requires an actual Medium-integrity Rickon token'
}

$root = 'C:\Kingdom LPE\Workstation Inventory'
$helper = Join-Path $root 'KingdomSessionHelper.exe'
if (-not (Test-Path -LiteralPath $helper -PathType Leaf)) {
    throw 'Approved neutral-fixture launcher is missing'
}
$subkey = 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\KingdomInventoryAgent.exe'
$expected = '"' + $helper + '"'
$base = [Microsoft.Win32.RegistryKey]::OpenBaseKey(
    [Microsoft.Win32.RegistryHive]::LocalMachine,
    [Microsoft.Win32.RegistryView]::Registry64
)
try {
    $read = $base.OpenSubKey($subkey, $false)
    if (-not $read) { throw 'Scoped IFEO key is not readable' }
    try {
        if ($read.GetValueNames() -contains 'Debugger') {
            throw 'Existing Debugger value; refusing to overwrite'
        }
    }
    finally { $read.Dispose() }

    $write = $base.OpenSubKey(
        $subkey,
        [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
        [System.Security.AccessControl.RegistryRights]::SetValue
    )
    if (-not $write) { throw 'Rickon lacks scoped SetValue access' }
    try {
        $write.SetValue('Debugger', $expected,
            [Microsoft.Win32.RegistryValueKind]::String)
    }
    finally { $write.Dispose() }
}
finally { $base.Dispose() }

$evidence = "C:\Users\Public\Documents\NORTH_T19_RDP_$Nonce.json"
if (Test-Path -LiteralPath $evidence) {
    throw 'Fresh nonce evidence path collision'
}
[pscustomobject]@{
    nonce = $Nonce
    account = $identity.Name
    sid = $identity.User.Value
    integrity_sid = 'S-1-16-8192'
    domain = $machine.Domain
    target_name = 'KingdomInventoryAgent.exe'
    helper = $helper
    debugger_value = $expected
    process_id = $PID
    session_id = (Get-Process -Id $PID).SessionId
    created_utc = [DateTime]::UtcNow.ToString('o')
} | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $evidence -Encoding UTF8

Write-Output 'NORTH_TOPIC19_RDP_RICKON_MEDIUM=PASS'
Write-Output 'NORTH_TOPIC19_RDP_IFEO_WRITE=PASS'
Write-Output "NORTH_TOPIC19_RDP_NONCE=$Nonce"
Write-Output 'Do not close this PowerShell while verifying the separate SYSTEM CMD.'
