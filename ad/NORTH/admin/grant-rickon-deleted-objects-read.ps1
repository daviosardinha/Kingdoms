# NORTH Objective 14. Applies only the Rickon reader fixture on WINTERFELL.
[CmdletBinding()]
param([switch]$Apply, [switch]$SystemStage, [string]$ReportPath)
$ErrorActionPreference = 'Stop'
$base = 'DC=north,DC=sevenkingdoms,DC=local'
$container = "CN=Deleted Objects,$base"
$readerName = 'NORTH\rickon.stark'
if ($ReportPath -notmatch '^C:\\Windows\\Temp\\north-o14-acl-[a-f0-9]{32}\.json$') { throw 'Report path rejected' }
$cs = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'WINTERFELL' -or $cs.Domain -ine 'north.sevenkingdoms.local' -or $cs.DomainRole -notin @(4,5)) { throw 'Wrong guest' }
Import-Module ActiveDirectory -ErrorAction Stop
if ((Get-ADRootDSE -Server localhost).defaultNamingContext -ine $base) { throw 'Wrong domain' }
$reader = Get-ADUser -Server localhost -Identity 'rickon.stark' -Properties SID
if ($reader.SamAccountName -ine 'rickon.stark' -or $reader.DistinguishedName -notlike "*,$base") { throw 'Reader mismatch' }
$fixture = @(Get-ADObject -Server localhost -IncludeDeletedObjects -SearchBase $container -SearchScope OneLevel -LDAPFilter '(&(isDeleted=TRUE)(name=NK-Deleted-Demo*))' -Properties isDeleted,lastKnownParent)
if ($fixture.Count -ne 1 -or $fixture[0].ObjectClass -ne 'user' -or $fixture[0].isDeleted -ne $true -or $fixture[0].lastKnownParent -ine "CN=Users,$base" -or $fixture[0].Name -notlike ('NK-Deleted-Demo' + [char]10 + 'DEL:*')) { throw 'Synthetic fixture mismatch' }

if ($SystemStage) {
    if ([Security.Principal.WindowsIdentity]::GetCurrent().User.Value -ne 'S-1-5-18') { throw 'SYSTEM required' }
    $result = [ordered]@{ Objective = '14'; Reader = $readerName; Fixture = 'NK-Deleted-Demo'; Status = 'Unverified'; Rights = 'List Contents, Read Property' }
    try {
        # Grant only when the exact reader lacks LC or RP. Preserve other ACEs.
        function Test-RickonRead {
            $acl = Get-Acl -LiteralPath ("AD:\" + $container)
            $sid = $reader.SID.Value
            $rules = @($acl.Access | Where-Object { $_.AccessControlType -eq 'Allow' -and ($_.IdentityReference.Value -eq $sid -or $_.IdentityReference.Value -ieq $readerName) })
            $list = $false
            $read = $false
            foreach ($rule in $rules) {
                if (($rule.ActiveDirectoryRights -band [System.DirectoryServices.ActiveDirectoryRights]::ListChildren) -ne 0) { $list = $true }
                if (($rule.ActiveDirectoryRights -band [System.DirectoryServices.ActiveDirectoryRights]::ReadProperty) -ne 0) { $read = $true }
            }
            return ($list -and $read)
        }
        if (-not (Test-RickonRead)) {
            # Microsoft and the original GOAD guide document LCRP for a
            # named reader. No rights granted to groups or other principals.
            $null = & dsacls.exe $container /G ($readerName + ':LCRP') 2>&1
            if ($LASTEXITCODE -ne 0) { throw 'ACL grant failed' }
        }
        if (-not (Test-RickonRead)) { throw 'ACL not verified' }
        $result.Status = 'Verified'
    } catch { $result.Status = 'Unverified' }
    $result | ConvertTo-Json -Compress | Set-Content -LiteralPath $ReportPath -Encoding UTF8
    if ($result.Status -ne 'Verified') { exit 2 }
    exit 0
}

if (-not $Apply) { throw 'Explicit -Apply required' }
if ([Security.Principal.WindowsIdentity]::GetCurrent().User.Value -eq 'S-1-5-18') { throw 'Invalid caller' }
if (-not $PSCommandPath -or $PSCommandPath -notmatch '^C:\\Windows\\Temp\\north-o14-acl-[a-f0-9]{32}\.ps1$') { throw 'Script path rejected' }
$taskName = 'NK-North-O14-' + [Guid]::NewGuid().ToString('N')
$argsFixed = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -SystemStage -ReportPath "' + $ReportPath + '"'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argsFixed
$principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$registered = $false
try {
    Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -ErrorAction Stop | Out-Null
    $registered = $true
    Start-ScheduledTask -TaskName $taskName -ErrorAction Stop
    $deadline = (Get-Date).AddSeconds(45)
    while (-not (Test-Path -LiteralPath $ReportPath) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-Path -LiteralPath $ReportPath)) { throw 'SYSTEM task timed out' }
    $result = Get-Content -LiteralPath $ReportPath -Raw | ConvertFrom-Json
    if ($result.Status -ne 'Verified' -or $result.Reader -ne $readerName -or $result.Objective -ne '14') { throw 'ACL verification failed' }
    $result | ConvertTo-Json -Compress
} finally {
    if ($registered) { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue }
}
