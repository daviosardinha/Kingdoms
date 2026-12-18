"""NORTH VMware time checks and explicit, reversible polling experiments."""
import os
from pathlib import Path
import re

DC = {
    'GOAD-DC01': ('10.4.20.10', 'KINGSLANDING', 'sevenkingdoms.local', 'NTP'),
    'GOAD-DC02': ('10.4.10.11', 'WINTERFELL', 'north.sevenkingdoms.local', 'NT5DS'),
}
PAIRED_TRIALS = ('pair', 'converge', 'overlap')
MEMBERS = {'GOAD-SRV02': '10.4.10.22', 'GOAD-WS01': '10.4.10.31'}
TRIALS = ('apply', 'restore', 'cold', *PAIRED_TRIALS, 'warm', 'baseline')
# Experimental headroom for the roughly 8s added on the first child sample
# in the three paired boots. This is separate from the common DC time policy.
ROOT_TRIAL_MAX_DISPERSION_S = 6.0


def installed_poll_owned(provider, machine, host):
    """Distinguish an explicit opt-in from an unrelated 64s W32Time sample.

    Called after WinRM comes up, before W32Time is necessarily running.
    Effective settings are checked separately after AD readiness. Unknown
    status must never silently select the unprotected startup path.
    """
    address, name, _, _ = DC[machine]
    if provider.lab_name != 'NORTH' or host != address:
        raise ValueError('unexpected NORTH controller')
    script = rf"""
$ErrorActionPreference = 'Stop'
if ($env:COMPUTERNAME -ine '{name}') {{ throw 'DC identity mismatch' }}
$key = 'HKLM:\SOFTWARE\Kingdoms'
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
    raise ValueError(f'{name} polling ownership could not be confirmed')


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
    if action == 'overlap' and not overlap_roster(provider):
        raise ValueError('overlap requires the installed NORTH roster and both member endpoints')
    running = provider._running_instance_vms()
    if running is None:
        raise ValueError('VMware running state unavailable')
    if action in ('cold', *PAIRED_TRIALS, 'baseline') and running:
        raise ValueError('cold measurement requires all five instance VMs stopped')
    if action in ('apply', 'warm') and set(running) != set(provider.goad_nomad_windows + ['GOAD-ROUTER']):
        raise ValueError('start NORTH normally before applying or measuring warm')
    return action


def poll_script(machine, host, action):
    address, name, domain, kind = DC[machine]
    if host != address or action not in TRIALS:
        raise ValueError('unexpected DC or trial action')
    return (f"$action = '{action}'\n$expected = '{name}'\n"
            f"$domain = '{domain}'\n$kind = '{kind}'\n" + _SCRIPT)


def check_dc(provider, machine, host, action, log):
    try:
        script = poll_script(machine, host, action)
        response = provider._lab_winrm_session(host).run_ps(script)
        expected = 10 if action in ('restore', 'baseline') else 6
        marker = f'NORTH_POLL_VERIFIED|{DC[machine][1]}|{action}|min=6|max={expected}'
        output = response.std_out.decode(errors='replace').strip()
        if response.status_code == 0 and marker in output.splitlines():
            log.success(output)
            return True
        log.error(f'NORTH: {machine} poll verification failed: '
                  + (response.std_err.decode(errors='replace').strip() or output or 'missing proof'))
    except Exception as exc:
        log.error(f'NORTH: {machine} poll trial failed: {exc}')
    return False


# Both measured DCs have the local 6/10 defaults. Only MaxPollInterval
# needs changing. Record ownership before writing so an interrupted run
# can be restored. Never assume an arbitrary existing 6/6 is ours.
_SCRIPT = r"""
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
if ((Get-ItemPropertyValue -Path "$base\Parameters" -Name Type) -ine $kind) { throw 'Unexpected time provider' }
$key = Get-Item $config
if ($key.GetValueKind('MaxPollInterval') -ne 'DWord' -or
    $key.GetValueKind('MinPollInterval') -ne 'DWord' -or
    $key.GetValue('MinPollInterval') -ne 6) { throw 'Unexpected local polling settings' }
$old = $key.GetValue('MaxPollInterval')
$owned = (Test-Path $owner) -and ((Get-Item $owner).GetValueNames() -contains 'NorthPollTrial')
if ($owned -and (Get-ItemPropertyValue -Path $owner -Name NorthPollTrial) -cne $token) { throw 'Trial marker mismatch' }
if ($old -notin 6,10 -or ($old -eq 6 -and !$owned)) { throw 'Unmanaged polling settings' }
$target = 6
if ($action -in 'restore','baseline') { $target = 10 }
if ($action -notin 'apply','restore','baseline' -and !$owned) { throw 'Apply the trial before measuring' }
if ($action -eq 'baseline' -and $owned) { throw 'Restore before baseline' }

function Confirm-Poll([int]$value) {
    $lines = @(& w32tm.exe /query /configuration)
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read effective W32Time settings' }
    $lines = @($lines | ForEach-Object { $_.Trim() })
    foreach ($pair in @("MinPollInterval: 6", "MaxPollInterval: $value", "Type: $kind")) {
        if ($lines -notcontains "$pair (Local)") { throw "Missing local W32Time setting $pair" }
    }
}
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
    $owned = $true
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
