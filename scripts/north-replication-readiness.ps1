# Run only after all NORTH DCs have passed isolated AD/time readiness.
# No topology, trust, DNS or machine-password changes.
$ErrorActionPreference = 'Stop'
$Env:ADPS_LoadDefaultDrive = '0'
Import-Module ActiveDirectory -ErrorAction Stop

$root = 'DC=sevenkingdoms,DC=local'
$common = @("CN=Configuration,$root", "CN=Schema,CN=Configuration,$root", "DC=ForestDnsZones,$root")
switch ($env:COMPUTERNAME) {
    'KINGSLANDING' {
        $dest = 'kingslanding.sevenkingdoms.local'
        $peer = 'winterfell.north.sevenkingdoms.local'
        $peerName = 'WINTERFELL'
        $peerIP = '10.4.10.11'
        $peerDomain = 'north.sevenkingdoms.local'
        $partitions = $common + "DC=north,$root"
    }
    'WINTERFELL' {
        $dest = 'winterfell.north.sevenkingdoms.local'
        $peer = 'kingslanding.sevenkingdoms.local'
        $peerName = 'KINGSLANDING'
        $peerIP = '10.4.20.10'
        $peerDomain = 'sevenkingdoms.local'
        $partitions = $common + $root
    }
    default { throw 'Unexpected NORTH replication destination' }
}
# Repadmin exposes application partitions which ADWS metadata omitted on
# both live NORTH DCs. Read only the local destination, never forest-wide.
function Read-ExpectedReplication {
    $raw = @(& repadmin.exe /showrepl $dest /csv)
    if ($LASTEXITCODE -ne 0) { throw 'Repadmin inbound replication query failed' }
    $lines = @($raw | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($lines.Count -lt 2 -or $lines[0] -notmatch '^"?showrepl_COLUMNS"?,') {
        throw 'Missing repadmin CSV header'
    }
    # Accept added columns in newer Windows builds, but require named fields.
    $rows = @($lines | ConvertFrom-Csv -ErrorAction Stop)
    if ($rows.Count -ne $partitions.Count) {
        throw "Unexpected inbound replication roster: count=$($rows.Count) expected=$($partitions.Count)"
    }
    $required = @('showrepl_COLUMNS','Destination DSA Site','Destination DSA',
        'Naming Context','Source DSA Site','Source DSA','Transport Type',
        'Number of Failures','Last Success Time','Last Failure Status')
    foreach ($column in $required) {
        if ($column -notin $rows[0].PSObject.Properties.Name) {
            throw "Missing replication CSV column: $column"
        }
    }
    foreach ($nc in $partitions) {
        $match = @($rows | Where-Object { $_.'Naming Context' -ieq $nc })
        if ($match.Count -ne 1) { throw "Missing or duplicate replication partition: $nc" }
        $row = $match[0]
        if ($row.showrepl_COLUMNS -ine 'showrepl_INFO' -or
            $row.'Destination DSA' -ine $env:COMPUTERNAME -or
            $row.'Source DSA' -ine $peerName -or
            $row.'Destination DSA Site' -ine 'Default-First-Site-Name' -or
            $row.'Source DSA Site' -ine 'Default-First-Site-Name' -or
            $row.'Transport Type' -ine 'RPC') {
            throw "Unexpected replication endpoint or transport: $nc"
        }
        $failures = 0
        if (-not [int]::TryParse([string]$row.'Number of Failures', [ref]$failures) -or $failures -lt 0) {
            throw "Invalid replication failure count: $nc"
        }
        $status = [string]$row.'Last Failure Status'
        if ($status -notmatch '^\s*(\d+)(?:\s|:|\(|$)') {
            throw "Invalid replication failure status: $nc"
        }
        $code = [long]$Matches[1]
        $lastSuccess = [datetime]::MinValue
        if (-not [datetime]::TryParse([string]$row.'Last Success Time', [ref]$lastSuccess) -or
            $lastSuccess -le [datetime]'2000-01-01') {
            throw "Incomplete prior replication evidence: $nc"
        }
        [PSCustomObject]@{
            Partition = $nc
            LastReplicationResult = $code
            ConsecutiveReplicationFailures = $failures
            LastReplicationSuccess = $lastSuccess
        }
    }
}

# Check the currently resolved endpoint before allowing any normal retry.
$addresses = @(Resolve-DnsName $peer -Type A -DnsOnly -Server 127.0.0.1 -ErrorAction Stop |
    Where-Object { $_.Type -eq 'A' } | Select-Object -ExpandProperty IPAddress -Unique)
if ($addresses.Count -ne 1 -or $addresses[0] -ne $peerIP) {
    throw 'Peer DNS does not resolve uniquely to the canonical exercise IP'
}
& nltest.exe "/dsgetdc:$peerDomain" /force | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Peer DC Locator not ready' }

$before = @(Read-ExpectedReplication)
$failed = @($before | Where-Object {
    $_.LastReplicationResult -ne 0 -or $_.ConsecutiveReplicationFailures -ne 0
})
# Validate all failures before retrying any. Do not repair unknown errors or
# perform forced/full replication, topology edits or trust resets.
foreach ($row in $failed) {
    if ($row.LastReplicationResult -notin @(1908, 8524)) {
        throw "Unexpected replication failure: $($row.Partition) rc=$($row.LastReplicationResult)"
    }
}

foreach ($row in $failed) {
    Write-Output "NORTH_REPLICATION_RETRY|partition=$($row.Partition)|rc=$($row.LastReplicationResult)"
    & repadmin.exe /replicate $dest $peer ([string]$row.Partition)
    if ($LASTEXITCODE -ne 0) { throw "Normal replication retry failed: $($row.Partition)" }
}

$after = @(Read-ExpectedReplication)
foreach ($row in $after) {
    if ($row.LastReplicationResult -ne 0 -or $row.ConsecutiveReplicationFailures -ne 0) {
        throw "Replication not converged: $($row.Partition)"
    }
    Write-Output "NORTH_REPLICATION_OK|partition=$($row.Partition)"
}
Write-Output 'KINGDOMS_NORTH_REPLICATION_READY'
