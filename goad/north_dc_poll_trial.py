"""NORTH VMware time checks and explicit, reversible polling experiments."""
import os
from pathlib import Path
import re

DC = {
    'GOAD-DC01': ('10.4.20.10', 'KINGSLANDING', 'sevenkingdoms.local', 'NTP'),
    'GOAD-DC02': ('10.4.10.11', 'WINTERFELL', 'north.sevenkingdoms.local', 'NT5DS'),
}
OVERLAP_TRIALS = ('overlap', 'root16')
PAIRED_TRIALS = ('pair', 'converge', *OVERLAP_TRIALS)
ROOT_ACTIONS = ('prepare16', 'finish16', 'root64')
MEMBERS = {'GOAD-SRV02': '10.4.10.22', 'GOAD-WS01': '10.4.10.31'}
TRIALS = ('apply', 'restore', 'cold', *PAIRED_TRIALS, 'warm', 'baseline', *ROOT_ACTIONS)
# Experimental headroom for the roughly 8s added on the first child sample
# in the three paired boots. This is separate from the common DC time policy.
ROOT_TRIAL_MAX_DISPERSION_S = 6.0


def installed_poll_owned(provider, machine, host, root16=False):
    """Distinguish an explicit opt-in from an unrelated 64s W32Time sample.

    Called after WinRM comes up, before W32Time is necessarily running.
    Effective settings are checked separately after AD readiness. Unknown
    status must never silently select the unprotected startup path.
    """
    address, name, _, _ = DC[machine]
    if provider.lab_name != 'NORTH' or host != address:
        raise ValueError('unexpected NORTH controller')
    staged = '$true' if root16 else '$false'
    script = rf"""
$ErrorActionPreference = 'Stop'
if ($env:COMPUTERNAME -ine '{name}') {{ throw 'DC identity mismatch' }}
$key = 'HKLM:\SOFTWARE\Kingdoms'
$staged = (Test-Path -LiteralPath $key) -and ((Get-Item -LiteralPath $key).GetValueNames() -contains 'NorthRoot16')
if ($staged -ne {staged}) {{ throw 'Unexpected root trial state. Check root64 recovery.' }}
if ($staged -and (Get-ItemPropertyValue -LiteralPath $key -Name NorthRoot16) -cne 'v1-KINGSLANDING-6-6') {{
    throw 'Unexpected root trial marker'
}}
if ((Test-Path -LiteralPath $key) -and
    ((Get-Item -LiteralPath $key).GetValueNames() -contains 'NorthPollTrial')) {{
    if ((Get-ItemPropertyValue -LiteralPath $key -Name NorthPollTrial) -cne 'v1-{name}-6-10') {{
        throw 'Unexpected polling marker'
    }}
    Write-Output 'NORTH_POLL_OWNER|{name}|managed'
}} else {{
    Write-Output 'NORTH_POLL_OWNER|{name}|absent'
}}
"""
    response = provider._lab_winrm_session(host).run_ps(script)
    if response.status_code == 0:
        marker = response.std_out.decode(errors='replace').strip()
        if marker == f'NORTH_POLL_OWNER|{name}|managed':
            return True
        if marker == f'NORTH_POLL_OWNER|{name}|absent':
            return False
    raise ValueError(f'{name} polling ownership could not be confirmed. Check for an interrupted root16-cycle.')


def overlap_roster(provider):
    """Only these two independent members have been tested together."""
    return (sorted(provider.goad_nomad_windows) == sorted([*DC, *MEMBERS])
            and all(provider.management_hosts.get(k) == v for k, v in MEMBERS.items()))


def selected_trial(provider, vm_name):
    action = os.getenv('NORTH_POLL_TRIAL')
    if not action:
        return None
    instance = os.getenv('NORTH_POLL_INSTANCE', '')
    if (action not in TRIALS
            or not re.fullmatch(r'[0-9a-f]{6}-north-vmware', instance)
            or provider.lab_name != 'NORTH' or vm_name is not None
            or Path(provider.path).resolve().parts[-2:] != (instance, 'provider')
            or provider.get_runtime_mode() != 'exercise'
            or any(provider.management_hosts.get(k) != v[0] for k, v in DC.items())):
        raise ValueError('expected full start of the selected NORTH exercise instance')
    if action in (*OVERLAP_TRIALS, *ROOT_ACTIONS) and not overlap_roster(provider):
        raise ValueError('overlap requires the installed NORTH roster and both member endpoints')
    running = provider._running_instance_vms()
    if running is None:
        raise ValueError('VMware running state unavailable')
    if action in ('cold', *PAIRED_TRIALS, 'baseline') and running:
        raise ValueError('cold measurement requires all five instance VMs stopped')
    if (action in ('apply', 'warm', 'prepare16', 'finish16')
            and set(running) != set(provider.goad_nomad_windows + ['GOAD-ROUTER'])):
        raise ValueError('start NORTH normally before applying or measuring warm')
    return action


def poll_script(machine, host, action):
    address, name, domain, kind = DC[machine]
    if host != address or action not in TRIALS:
        raise ValueError('unexpected DC or trial action')
    body = _ENROLL if action in ('apply', 'restore') else _VERIFY
    return (f"$action = '{action}'\n$expected = '{name}'\n"
            f"$domain = '{domain}'\n$kind = '{kind}'\n" + body)


def check_dc(provider, machine, host, action, log):
    try:
        script = poll_script(machine, host, action)
        response = provider._lab_winrm_session(host).run_ps(script)
        expected = 10 if action in ('restore', 'baseline') else 6
        minimum = 6
        if machine == 'GOAD-DC01' and action == 'root16':
            minimum = expected = 4
        marker = f'NORTH_POLL_VERIFIED|{DC[machine][1]}|{action}|min={minimum}|max={expected}'
        output = response.std_out.decode(errors='replace').strip()
        if response.status_code == 0 and output == marker:
            log.success(output)
            return True
        log.error(f'NORTH: {machine} poll verification failed: '
                  + (response.std_err.decode(errors='replace').strip() or output or 'missing proof'))
    except Exception as exc:
        log.error(f'NORTH: {machine} poll trial failed: {exc}')
    return False


# Keep the encoded WinRM arguments within the size of the original trial.
# Send registry writes only to explicit setup and recovery operations.
_GUARDS = r"""
$ErrorActionPreference = 'Stop'
$sys = Get-CimInstance Win32_ComputerSystem
if ($sys.Name -ine $expected -or $sys.Domain -ine $domain -or $sys.DomainRole -notin 4,5) {
    throw 'DC identity mismatch'
}
$base = 'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time'
$config = "$base\Config"
$owner = 'HKLM:\SOFTWARE\Kingdoms'
$token = "v1-$expected-6-10"
$policy = 'HKLM:\SOFTWARE\Policies\Microsoft\W32Time\Config'
if ((Test-Path $policy) -and ((Get-Item $policy).GetValueNames() -match '^(Min|Max)PollInterval$')) {
    throw 'Group Policy controls polling'
}
$params = Get-ItemProperty "$base\Parameters"
if ($params.Type -ine $kind) { throw 'Unexpected provider' }
$key = Get-Item $config
foreach ($field in 'MinPollInterval','MaxPollInterval') {
    if ($key.GetValueKind($field) -ne 'DWord') { throw 'Unexpected poll type' }
}
$minimum = $key.GetValue('MinPollInterval')
$old = $key.GetValue('MaxPollInterval')
$tags = if (Test-Path $owner) { Get-Item $owner }
$owned = $tags -and ($tags.GetValueNames() -contains 'NorthPollTrial')
if ($owned -and $tags.GetValue('NorthPollTrial') -cne $token) { throw 'Trial marker mismatch' }
$staged = $tags -and ($tags.GetValueNames() -contains 'NorthRoot16')
"""

_EFFECTIVE = r"""
function Confirm-Poll([int]$value, [int]$floor = 6) {
    $lines = @(& w32tm.exe /query /configuration | ForEach-Object { $_.Trim() })
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read W32Time' }
    foreach ($pair in "MinPollInterval: $floor", "MaxPollInterval: $value", "Type: $kind") {
        if ($lines -notcontains "$pair (Local)") { throw "Missing $pair" }
    }
}
"""

_VERIFY = _GUARDS + _EFFECTIVE + r"""
if ($action -eq 'root16' -and $expected -eq 'KINGSLANDING') {
    if (!$owned -or !$staged -or $tags.GetValue('NorthRoot16') -cne 'v1-KINGSLANDING-6-6' -or
        $minimum -ne 4 -or $old -ne 4 -or $params.NtpServer -ine '10.4.20.1,0x8') { throw 'Invalid root trial' }
    Confirm-Poll 4 4
} else {
    $baseline = $action -eq 'baseline'
    $target = if ($baseline) { 10 } else { 6 }
    if ($staged -or ($baseline -and $owned) -or (!$baseline -and !$owned) -or
        $minimum -ne 6 -or $old -ne $target) {
        throw 'Unexpected polling limits or ownership'
    }
    Confirm-Poll $target
}
Write-Output "NORTH_POLL_VERIFIED|$expected|$action|min=$minimum|max=$old"
"""

_ENROLL = _GUARDS + _EFFECTIVE + r"""
if ($staged) { throw 'Use root64 first' }
if ($minimum -ne 6 -or $old -notin 6,10 -or ($old -eq 6 -and !$owned)) { throw 'Unmanaged polling settings' }
$target = if ($action -eq 'restore') { 10 } else { 6 }
function Update-Poll([int]$value) {
    Set-ItemProperty -Path $config -Name MaxPollInterval -Value $value
    & w32tm.exe /config /update | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'W32Time reload failed' }
    Confirm-Poll $value
}

if ($action -eq 'apply' -and !$owned) {
    Confirm-Poll 10
    if (!(Test-Path $owner)) { New-Item -Path $owner | Out-Null }
    New-ItemProperty -Path $owner -Name NorthPollTrial -PropertyType String -Value $token | Out-Null
}
if ($action -eq 'restore' -and $owned) {
    Update-Poll 10
    Remove-ItemProperty -Path $owner -Name NorthPollTrial
} elseif ($action -eq 'apply' -and $old -eq 10) {
    try { Update-Poll 6 } catch {
        $reason = $_.Exception.Message
        Update-Poll 10
        throw "Reverted MaxPollInterval after: $reason"
    }
} else {
    if ($old -ne $target) { throw 'Unexpected polling limits for measurement' }
    Confirm-Poll $target
}
Write-Output "NORTH_POLL_VERIFIED|$expected|$action|min=6|max=$target"
"""


def change_root_poll(provider, action, log):
    """Stage before shutdown or return only our own DC01 setting to 6/6."""
    host, name, domain, kind = DC['GOAD-DC01']
    if (action not in ROOT_ACTIONS or provider.lab_name != 'NORTH'
            or provider.management_hosts.get('GOAD-DC01') != host):
        return False
    body = _STAGE if action == 'prepare16' else _RETURN
    script = (f"$action = '{action}'\n$expected = '{name}'\n"
              f"$domain = '{domain}'\n$kind = '{kind}'\n" + body)
    expected = 'NORTH_ROOT_STAGED|next_boot_s=16' if action == 'prepare16' else 'NORTH_ROOT_RESTORED|poll_s=64'
    try:
        response = provider._lab_winrm_session(host).run_ps(script)
        if response.status_code == 0 and response.std_out.decode(errors='replace').strip() == expected:
            log.success(expected)
            return True
        log.error('NORTH: DC01 polling change unconfirmed: '
                  + (response.std_err.decode(errors='replace').strip() or 'missing proof'))
    except Exception as exc:
        log.error(f'NORTH: DC01 polling change unconfirmed: {exc}')
    return False


# Only an enrolled KINGSLANDING may change. The distinct marker records
# the prior 6/6 state before either write, including for partial recovery.
_ROOT_CHANGE = _GUARDS + r"""
if (!$owned -or $params.NtpServer -ine '10.4.20.1,0x8') { throw 'Expected the NORTH router peer' }
$rootToken = 'v1-KINGSLANDING-6-6'
if ($staged -and $tags.GetValue('NorthRoot16') -cne $rootToken) { throw 'Root marker mismatch' }
function Confirm-Stored([int]$value) {
    $stored = Get-ItemProperty $config
    if ($stored.MinPollInterval -ne $value -or $stored.MaxPollInterval -ne $value) { throw 'Polling readback failed' }
}
"""

# Stage without a live reload. On failure raise the maximum first, so
# interruption never leaves the minimum above the maximum.
_STAGE = _ROOT_CHANGE + _EFFECTIVE + r"""
if ($staged -or $minimum -ne 6 -or $old -ne 6) { throw 'Expected clean DC01 enrollment' }
Confirm-Poll 6
New-ItemProperty -Path $owner -Name NorthRoot16 -PropertyType String -Value $rootToken | Out-Null
try {
    Set-ItemProperty -Path $config -Name MinPollInterval -Value 4
    Set-ItemProperty -Path $config -Name MaxPollInterval -Value 4
    Confirm-Stored 4
} catch {
    $reason = $_.Exception.Message
    Set-ItemProperty -Path $config -Name MaxPollInterval -Value 6
    Set-ItemProperty -Path $config -Name MinPollInterval -Value 6
    Confirm-Stored 6
    Remove-ItemProperty -Path $owner -Name NorthRoot16
    throw "Reverted staging: $reason"
}
Write-Output 'NORTH_ROOT_STAGED|next_boot_s=16'
"""

_RETURN = _ROOT_CHANGE + _EFFECTIVE + r"""
if ($staged) {
    if ("$minimum/$old" -notin '4/4','4/6','6/6') { throw 'Unknown DC01 state' }
    Set-ItemProperty -Path $config -Name MaxPollInterval -Value 6
    Set-ItemProperty -Path $config -Name MinPollInterval -Value 6
    Confirm-Stored 6
    & w32tm.exe /config /update | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Reload failed' }
    Confirm-Poll 6
    Remove-ItemProperty -Path $owner -Name NorthRoot16
} else {
    if ($action -ne 'root64') { throw 'Missing marker' }
    Confirm-Stored 6
    Confirm-Poll 6
}
Write-Output 'NORTH_ROOT_RESTORED|poll_s=64'
"""
