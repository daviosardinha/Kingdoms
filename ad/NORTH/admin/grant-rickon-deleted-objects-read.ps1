# NORTH Objective 14: named Rickon deleted-object metadata read grant.
# Administrative fixture for the isolated NORTH learning environment only.
# Do not change unrelated domain ACLs, user groups, network or lab lifecycle.
[CmdletBinding()]
param([switch]$Apply, [switch]$SystemStage, [string]$ReportPath)

$ErrorActionPreference = 'Stop'
$base = 'DC=north,DC=sevenkingdoms,DC=local'
$container = "CN=Deleted Objects,$base"
$readerName = 'NORTH\rickon.stark'
$step = 'ReportPath'
$taskRegistered = $false
$taskName = $null

if ($ReportPath -notmatch '^C:\\Windows\\Temp\\north-o14-acl-[a-f0-9]{32}\.json$') {
    throw 'Report path rejected'
}

function Publish-Result([string]$status, [string]$stage) {
    [ordered]@{
        Objective = '14'
        Reader = $readerName
        Fixture = 'NK-Deleted-Demo'
        Status = $status
        Stage = $stage
        Rights = 'List Contents, Read Property'
    } | ConvertTo-Json -Compress | Set-Content -LiteralPath $ReportPath -Encoding UTF8
}

try {
    $step = 'GuestIdentity'
    $cs = Get-CimInstance Win32_ComputerSystem
    if ($env:COMPUTERNAME -ine 'WINTERFELL' -or
        $cs.Domain -ine 'north.sevenkingdoms.local' -or
        -not $cs.PartOfDomain -or $cs.DomainRole -notin @(4,5)) {
        throw 'Wrong guest'
    }

    $step = 'DirectoryIdentity'
    Import-Module ActiveDirectory -ErrorAction Stop
    if ((Get-ADRootDSE -Server localhost).defaultNamingContext -ine $base) {
        throw 'Wrong domain'
    }

    $step = 'ReaderIdentity'
    $reader = Get-ADUser -Server localhost -Identity 'rickon.stark'
    if ($reader.SamAccountName -ine 'rickon.stark' -or
        $reader.DistinguishedName -notlike "*,$base") {
        throw 'Reader mismatch'
    }

    if ($SystemStage) {
        $step = 'SystemIdentity'
        if ([Security.Principal.WindowsIdentity]::GetCurrent().User.Value -ne 'S-1-5-18') {
            throw 'SYSTEM required'
        }

        # This protected-container check must run as SYSTEM. Previously it ran
        # under the management identity and could fail before the task started.
        $step = 'SyntheticFixture'
        $fixture = @(Get-ADObject -Server localhost -IncludeDeletedObjects -SearchBase $container -SearchScope OneLevel -LDAPFilter '(&(isDeleted=TRUE)(name=NK-Deleted-Demo*))' -Properties isDeleted,lastKnownParent)
        if ($fixture.Count -ne 1 -or $fixture[0].ObjectClass -ne 'user' -or
            $fixture[0].isDeleted -ne $true -or
            $fixture[0].lastKnownParent -ine "CN=Users,$base" -or
            $fixture[0].Name -notlike ('NK-Deleted-Demo' + [char]10 + 'DEL:*')) {
            throw 'Synthetic fixture mismatch'
        }

        $step = 'ReadExistingAcl'
        function Test-RickonRead {
            $acl = Get-Acl -LiteralPath ("AD:\" + $container)
            $sid = $reader.SID.Value
            $rules = @($acl.Access | Where-Object {
                $_.AccessControlType -eq 'Allow' -and
                ($_.IdentityReference.Value -eq $sid -or
                 $_.IdentityReference.Value -ieq $readerName)
            })
            $list = $false
            $read = $false
            foreach ($rule in $rules) {
                if (($rule.ActiveDirectoryRights -band [System.DirectoryServices.ActiveDirectoryRights]::ListChildren) -ne 0) {
                    $list = $true
                }
                if (($rule.ActiveDirectoryRights -band [System.DirectoryServices.ActiveDirectoryRights]::ReadProperty) -ne 0) {
                    $read = $true
                }
            }
            return ($list -and $read)
        }

        if (-not (Test-RickonRead)) {
            $step = 'GrantReaderAcl'
            $null = & dsacls.exe $container /G ($readerName + ':LCRP') 2>&1
            if ($LASTEXITCODE -ne 0) {
                throw 'Directory ACL grant failed'
            }
        }

        $step = 'VerifyReaderAcl'
        if (-not (Test-RickonRead)) {
            throw 'Reader ACL could not be verified'
        }

        Publish-Result 'Verified' 'Complete'
        exit 0
    }

    $step = 'OperatorScope'
    if (-not $Apply) { throw 'Explicit -Apply required' }
    if ([Security.Principal.WindowsIdentity]::GetCurrent().User.Value -eq 'S-1-5-18') {
        throw 'Unexpected operator identity'
    }
    if (-not $PSCommandPath -or
        $PSCommandPath -notmatch '^C:\\Windows\\Temp\\north-o14-acl-[a-f0-9]{32}\.ps1$') {
        throw 'Script path rejected'
    }

    $taskName = 'NK-North-O14-' + [Guid]::NewGuid().ToString('N')
    $taskArguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -SystemStage -ReportPath "' + $ReportPath + '"'
    $step = 'RegisterTask'
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $taskArguments
    $principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -ErrorAction Stop | Out-Null
    $taskRegistered = $true

    $step = 'StartTask'
    Start-ScheduledTask -TaskName $taskName -ErrorAction Stop

    $step = 'WaitForResult'
    $deadline = (Get-Date).AddSeconds(45)
    while (-not (Test-Path -LiteralPath $ReportPath) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 500
    }
    if (-not (Test-Path -LiteralPath $ReportPath)) {
        throw 'SYSTEM task did not return a report'
    }

    $step = 'VerifyReport'
    $result = Get-Content -LiteralPath $ReportPath -Raw | ConvertFrom-Json
    if ($result.Status -ne 'Verified' -or $result.Reader -ne $readerName -or
        $result.Objective -ne '14') {
        throw 'SYSTEM stage reported a non-verified result'
    }
    exit 0
} catch {
    # Never include raw exception text, identities, or secrets in diagnostics.
    # Preserve a more specific SYSTEM-stage status if already produced.
    try {
        if (-not (Test-Path -LiteralPath $ReportPath)) {
            Publish-Result 'Failed' $step
        }
    } catch { }
    exit 1
} finally {
    if ($taskRegistered) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    }
}
