#!/usr/bin/env python3
"""One-time NORTH Objective 14 training-description correction.

This narrowly scoped migration is run from the Kali VMware Workstation host.
It restores only the known synthetic deleted reaper_svc object on WINTERFELL,
changes the fake training description, and deletes the disabled object again.
It refuses live account collisions, unknown deleted objects or descriptions.
No domain/network/ACL/recycle-bin changes or arbitrary target selection.

The local VMware vmrun tool accepts a guest password in process arguments;
use only on your owned, isolated NORTH lab's management host.
"""

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import uuid

# This identity is visible in the operator's confirmed Rickon LDAP screenshot.
TARGET_GUID = 'd545584d-a15f-430e-90ce-e149c2c6d4ad'

# This script is intentionally not an automatic fixture/provisioning hook.
GUEST_PS = r'''[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
if (-not $Apply) { throw 'Explicit -Apply required.' }
$cs = Get-CimInstance Win32_ComputerSystem
if ($env:COMPUTERNAME -ine 'WINTERFELL' -or
    $cs.Domain -ine 'north.sevenkingdoms.local' -or
    -not $cs.PartOfDomain -or $cs.DomainRole -notin @(4,5)) {
    throw 'Unexpected guest identity.'
}
Import-Module ActiveDirectory -ErrorAction Stop
$server = 'localhost'
$root = Get-ADRootDSE -Server $server
$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'
if ($root.defaultNamingContext -ine $domainDn) { throw 'Unexpected directory.' }
$parent = 'CN=Users,' + $domainDn
$deletedBase = 'CN=Deleted Objects,' + $domainDn
$name = 'reaper_svc'
$guid = [Guid]'d545584d-a15f-430e-90ce-e149c2c6d4ad'
$oldText = 'Legacy Pass: Reaper123 Vault!'
$newText = 'Legacy Pass: Reaper123_Vault!'

# Exactly one deleted candidate, and GUID must match known lab proof.
$matches = @(Get-ADObject -Server $server -IncludeDeletedObjects -SearchBase $deletedBase -SearchScope OneLevel -LDAPFilter '(&(isDeleted=TRUE)(name=reaper_svc*))' -Properties isDeleted,isRecycled,lastKnownParent,description,objectGUID)
if ($matches.Count -ne 1) { throw 'Expected exactly one deleted reaper_svc object.' }
$obj = $matches[0]
if ($obj.ObjectGUID -ne $guid -or $obj.ObjectClass -ne 'user' -or
    $obj.isDeleted -ne $true -or $obj.isRecycled -eq $true -or
    $obj.lastKnownParent -ine $parent -or
    $obj.Name -notlike ($name + [char]10 + 'DEL:*')) {
    throw 'Deleted object differs from the verified training fixture.'
}
$active = @(Get-ADObject -Server $server -SearchBase $domainDn -LDAPFilter '(|(cn=reaper_svc)(sAMAccountName=reaper_svc))')
if ($active.Count -ne 0) { throw 'Active account name collision; no changes made.' }

if ($obj.Description -ceq $newText) {
    $state = 'AlreadyCorrect'
} elseif ($obj.Description -ceq $oldText) {
    Restore-ADObject -Server $server -Identity $guid -TargetPath $parent -Confirm:$false -ErrorAction Stop
    # Do not delete the restored account unless its identity and disabled state match.
    $restored = Get-ADUser -Server $server -Identity $guid -Properties Description
    if ($restored.Enabled -or $restored.SamAccountName -ine $name -or
        $restored.DistinguishedName -ine ('CN=' + $name + ',' + $parent) -or
        $restored.Description -cne $oldText) {
        throw 'Restored fixture verification failed. Account left intact for inspection.'
    }
    Set-ADUser -Server $server -Identity $guid -Description $newText -ErrorAction Stop
    $updated = Get-ADUser -Server $server -Identity $guid -Properties Description
    if ($updated.Enabled -or $updated.Description -cne $newText) {
        throw 'Updated fixture verification failed. Account left intact for inspection.'
    }
    Remove-ADUser -Server $server -Identity $guid -Confirm:$false -ErrorAction Stop
    $state = 'UpdatedAndDeleted'
} else {
    throw 'Unexpected description on deleted fixture. No changes made.'
}
$after = Get-ADObject -Server $server -Identity $guid -IncludeDeletedObjects -Properties description,isDeleted,lastKnownParent,isRecycled
if ($after.ObjectGUID -ne $guid -or $after.isDeleted -ne $true -or
    $after.isRecycled -eq $true -or $after.ObjectClass -ne 'user' -or
    $after.Description -cne $newText -or $after.lastKnownParent -ine $parent) {
    throw 'Post-deletion verification failed.'
}
[ordered]@{
    Objective = '14'
    Sample = $name
    Status = $state
    Description = $after.Description
    ObjectGUID = $after.ObjectGUID.ToString()
    IsDeleted = [bool]$after.isDeleted
    LastKnownParent = $after.lastKnownParent
    AccessControl = 'Unchanged'
} | ConvertTo-Json
'''


class Blocked(Exception):
    pass


def run(stage, command, timeout=60):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Blocked(f'{stage}: could not execute ({type(exc).__name__})') from None
    if result.returncode:
        raise Blocked(f'{stage}: command failed (exit {result.returncode})')
    return result.stdout


def vmx_for_existing_north(root, given):
    provider = given.resolve(strict=True)
    workspace = (root / 'workspace').resolve(strict=True)
    if (provider.name != 'provider' or provider.parent.parent != workspace
            or not provider.parent.name.endswith('-north-vmware')):
        raise Blocked('Provider path is not inside the owned NORTH workspace')
    mode = provider / '.goad-nomad-mode'
    if mode.is_symlink() or mode.read_text().strip() != 'exercise':
        raise Blocked('NORTH exercise mode not proven')
    run('NORTH ownership', ['sudo', '-n', 'bash', str(root / 'scripts/setup-vmware-networks.sh'),
                            '--north', 'verify', '--provider-dir', str(provider)])
    state = provider / '.vagrant/machines/GOAD-DC02/vmware_desktop'
    ident = state / 'id'
    if ident.is_symlink() or not ident.is_file():
        raise Blocked('No registered WINTERFELL VM identity')
    vmx = Path(ident.read_text().strip())
    if (not vmx.is_absolute() or not vmx.is_file() or vmx.is_symlink()
            or vmx.suffix.lower() != '.vmx'
            or not vmx.resolve().is_relative_to(state.resolve())):
        raise Blocked('WINTERFELL VMX registration does not match the owned provider')
    if str(vmx) not in run('VMware inventory', ['vmrun','-T','ws','list']).splitlines():
        raise Blocked('WINTERFELL VM is not running')
    if run('VMware Tools', ['vmrun','-T','ws','checkToolsState',str(vmx)]).strip().lower() != 'running':
        raise Blocked('WINTERFELL VMware Tools is not ready')
    return vmx


def lab_password():
    value = os.environ.get('KINGDOMS_NORTH_VAGRANT_PASSWORD')
    if value:
        return value
    path = Path.home() / '.config/kingdoms/north-vagrant-password'
    try:
        mode = path.lstat()
        if (not stat.S_ISREG(mode.st_mode) or mode.st_uid != os.getuid()
                or stat.S_IMODE(mode.st_mode) != 0o600):
            raise Blocked('Guest credential file ownership or mode is not safe (must be 0600)')
        value = path.read_text().rstrip('\r\n')
        if not value:
            raise Blocked('Guest credential file is empty')
        return value
    except FileNotFoundError:
        raise Blocked('Existing NORTH guest credential file missing') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider-dir', required=True, type=Path)
    parser.add_argument('--apply', action='store_true', help='Explicitly apply the one-time migration')
    opts = parser.parse_args()
    if not opts.apply:
        print('BLOCKED: --apply is required. No AD changes performed.', file=sys.stderr)
        return 2
    root = Path.cwd().resolve()
    try:
        vmx = vmx_for_existing_north(root, opts.provider_dir)
        password = lab_password()
        auth = ['vmrun', '-T', 'ws', '-gu', 'vagrant', '-gp', password]
        nonce = uuid.uuid4().hex
        guest_script = r'C:\Windows\Temp\north-o14-desc-' + nonce + '.ps1'
        guest_report = r'C:\Windows\Temp\north-o14-desc-' + nonce + '.json'
        report = None
        errors = []
        with tempfile.TemporaryDirectory(prefix='north-reaper-desc-') as tmp:
            source = Path(tmp) / 'update.ps1'
            result_file = Path(tmp) / 'report.json'
            source.write_text(GUEST_PS, encoding='utf-8')
            try:
                run('Upload one-purpose verified lab script', auth + [
                    'copyFileFromHostToGuest', str(vmx), str(source), guest_script])
                expr = ("& '" + guest_script + "' -Apply | Set-Content -LiteralPath '" +
                        guest_report + "' -Encoding UTF8")
                run('Apply one-time description update', auth + [
                    'runProgramInGuest', str(vmx),
                    r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
                    '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                    '-Command', expr], timeout=120)
                run('Read the bounded JSON result', auth + [
                    'copyFileFromGuestToHost', str(vmx), guest_report, str(result_file)])
                report = json.loads(result_file.read_text(encoding='utf-8-sig'))
                if (not isinstance(report, dict) or
                    report.get('Objective') != '14' or
                    report.get('Sample') != 'reaper_svc' or
                    report.get('ObjectGUID','').lower() != TARGET_GUID or
                    report.get('Status') not in ('UpdatedAndDeleted','AlreadyCorrect') or
                    report.get('Description') != 'Legacy Pass: Reaper123_Vault!' or
                    report.get('IsDeleted') is not True or
                    report.get('AccessControl') != 'Unchanged'):
                    raise Blocked('Unexpected guest report; success not established')
            finally:
                for guest_path in (guest_report, guest_script):
                    try:
                        run('Clean temporary guest file', auth + [
                            'deleteFileInGuest', str(vmx), guest_path])
                    except Blocked as exc:
                        errors.append(str(exc))
                auth.clear()
                password = None
        if errors:
            raise Blocked('Guest cleanup not complete; do not silently retry')
        print(json.dumps(report, indent=2))
        print('[PASS] Exact synthetic deleted object now retains corrected description.')
        print('NEXT: rerun Rickon LDAP validation from Kali.')
        return 0
    except (Blocked, OSError, ValueError, KeyError, EOFError, KeyboardInterrupt) as exc:
        print('BLOCKED: ' + (str(exc) if isinstance(exc, Blocked)
                             else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
