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
$peerDN = "CN=NTDS Settings,CN=$peerName,CN=Servers,CN=Default-First-Site-Name,CN=Sites,CN=Configuration,$root"

function Read-ExpectedReplication {
    # On the live Server 2019 DCs, the wildcard query omitted the
    # ForestDnsZones application partition although repadmin reported it.
    # Query the exact expected naming contexts individually. Do not waive
    # any expected partition or silently accept additional partners.
    foreach ($nc in $partitions) {
        $rows = @(Get-ADReplicationPartnerMetadata -Target $dest -Scope Server -Partition $nc -PartnerType Inbound -ErrorAction Stop)
        if ($rows.Count -ne 1) {
            throw "Unexpected inbound replication roster: partition=$nc count=$($rows.Count) expected=1"
        }
        $row = $rows[0]
        if ($row.Partition -ine $nc -or $row.Partner -ine $peerDN -or
            $row.Server -ine $dest -or [string]$row.PartnerType -ine 'Inbound') {
            throw "Unexpected replication endpoint or partition: $nc"
        }
        if ($null -eq $row.LastReplicationResult -or
            $null -eq $row.ConsecutiveReplicationFailures -or
            $null -eq $row.LastReplicationSuccess -or
            $row.LastReplicationSuccess -le [datetime]'2000-01-01') {
            throw "Incomplete prior replication evidence: $nc"
        }
        $row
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
