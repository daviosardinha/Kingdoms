"""Offline checks for the opt-in NORTH poll experiment, no live VMware or WinRM."""
import ast
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

from goad.north_dc_poll_trial import DC, TRIALS, change_root_poll, check_dc, poll_script, selected_trial

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = 'cd34fb-north-vmware'
ENV = {'NORTH_POLL_TRIAL': 'cold', 'NORTH_POLL_INSTANCE': INSTANCE}


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock(lab_name='NORTH', path=f'/workspace/{INSTANCE}/provider',
                             goad_nomad_windows=list(DC) + ['GOAD-SRV02', 'GOAD-WS01'],
                             management_hosts={k: v[0] for k, v in DC.items()})
        self.provider.get_runtime_mode.return_value = 'exercise'
        self.provider._running_instance_vms.return_value = []

    def test_default_does_nothing(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(selected_trial(self.provider, None))
            self.provider._running_instance_vms.assert_not_called()

    def test_pair_blocks_child_power_until_root_passes(self):
        self.check_root_order('pair', {})

    def test_converge_blocks_child_power_until_root_passes(self):
        self.check_root_order('converge', {'require_root_convergence': True})
        script = poll_script('GOAD-DC01', DC['GOAD-DC01'][0], 'converge')
        self.assertIn("$action = 'converge'", script)
        self.assertIn("(!$baseline -and !$owned)", script)

    @patch.dict(os.environ, NORTH_POLL_INSTANCE=INSTANCE)
    def check_root_order(self, mode, root_options):
        os.environ['NORTH_POLL_TRIAL'] = mode
        source = ROOT / 'goad/provider/vagrant/vmware_kingdoms.py'
        node = next(n for n in ast.walk(ast.parse(source.read_text()))
                    if isinstance(n, ast.FunctionDef) and n.name == '_start_existing_instance')
        ns = dict(time=Mock(), Log=Mock(), subprocess=Mock())
        ns['time'].monotonic.return_value = 10
        ns['subprocess'].run.return_value.returncode = 0
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
        p = self.provider
        p._vmx_path.side_effect = lambda name: name + '.vmx'
        p._wait_installed_ad_ready.return_value = False
        self.assertFalse(ns[node.name](p))
        p._wait_installed_ad_ready.assert_called_once_with(
            'GOAD-DC01', DC['GOAD-DC01'][0], timeout=300, root_power_on=10, **root_options)
        run = ns['subprocess'].run
        self.assertEqual([c.args[0][-2] for c in run.call_args_list], ['GOAD-DC01.vmx'])
        run.reset_mock()
        p._wait_installed_ad_ready.side_effect = [True, False]
        with patch('goad.north_dc_poll_trial.check_dc', return_value=True):
            self.assertFalse(ns[node.name](p))
        self.assertEqual([c.args[0][-2] for c in run.call_args_list],
                         ['GOAD-DC01.vmx', 'GOAD-DC02.vmx'])
        p._wait_installed_ad_ready.assert_called_with(
            'GOAD-DC02', DC['GOAD-DC02'][0], timeout=600, fixed_poll=True)
        p._running_instance_vms.return_value = ['GOAD-DC02']
        self.assertRaises(ValueError, selected_trial, p, None)

    @patch.dict(os.environ, ENV)
    def test_cold_and_warm_are_distinct(self):
        p = self.provider
        self.assertEqual(selected_trial(p, None), 'cold')
        p._running_instance_vms.return_value = ['GOAD-ROUTER']
        self.assertRaises(ValueError, selected_trial, p, None)
        with patch.dict(os.environ, NORTH_POLL_TRIAL='apply'):
            self.assertRaises(ValueError, selected_trial, p, None)
            p._running_instance_vms.return_value = p.goad_nomad_windows + ['GOAD-ROUTER']
            self.assertEqual(selected_trial(p, None), 'apply')

    @patch.dict(os.environ, ENV)
    def test_instance_scope(self):
        p = self.provider
        self.assertRaises(ValueError, selected_trial, p, 'GOAD-DC01')
        for field, value in [('lab_name', 'GOAD'), ('path', '/other/provider'), ('management_hosts', {})]:
            with patch.object(p, field, value):
                self.assertRaises(ValueError, selected_trial, p, None)
        self.assertRaises(ValueError, poll_script, 'GOAD-DC01', DC['GOAD-DC02'][0], 'apply')
        p.get_runtime_mode.return_value = 'provisioning'
        self.assertRaises(ValueError, selected_trial, p, None)

    def test_exact_effective_proof_required(self):
        p = self.provider
        remote = p._lab_winrm_session.return_value.run_ps
        marker = b'NORTH_POLL_VERIFIED|WINTERFELL|cold|min=6|max=6'
        for rc, data, ok in [(0, marker, True), (1, marker, False), (0, b'', False),
                             (0, marker+b'0', False), (0, marker.replace(b'cold', b'apply'), False)]:
            remote.return_value = Mock(status_code=rc, std_out=data, std_err=b'')
            self.assertEqual(check_dc(p, 'GOAD-DC02', DC['GOAD-DC02'][0], 'cold', Mock()), ok)

    def test_change_scope_and_recovery(self):
        ps = poll_script('GOAD-DC01', '10.4.20.10', 'apply')
        for guard in ('DomainRole', 'GetValueKind', 'Group Policy', 'Unmanaged polling',
                      'Confirm-Poll 10', 'New-ItemProperty'):
            self.assertLess(ps.index(guard), ps.index('try { Update-Poll 6'))
        self.assertIn('Update-Poll 10', ps.split('catch {')[1])
        for token in ('/resync', '/rediscover', 'Restart-Service', 'Set-Date', 'Set-ItemProperty -Path $config -Name Min'):
            self.assertNotIn(token, ps)

    def test_bounded_commands_and_read_only_verification(self):
        for action in TRIALS:
            for machine, (host, *_) in DC.items():
                script = poll_script(machine, host, action)
                self.assertLess(len(base64.b64encode(script.encode('utf-16-le'))), 8050)
                if action not in ('apply', 'restore'):
                    for op in ('Set-ItemProperty', 'Remove-ItemProperty', 'New-Item', '/config /update'):
                        self.assertNotIn(op, script)

    def test_root16_configuration_proof_is_specific_to_dc01(self):
        run = self.provider._lab_winrm_session.return_value.run_ps
        for machine, expected in (('GOAD-DC01', 4), ('GOAD-DC02', 6)):
            address, name, _, _ = DC[machine]
            for value in (4, 6):
                marker = f'NORTH_POLL_VERIFIED|{name}|root16|min={value}|max={value}'
                run.return_value = Mock(status_code=0, std_out=marker.encode(), std_err=b'')
                self.assertEqual(check_dc(self.provider, machine, address, 'root16', Mock()), value == expected)

    def test_root_change_proofs_and_rollback_guards(self):
        run = self.provider._lab_winrm_session.return_value.run_ps
        for action, marker in (('prepare16', b'NORTH_ROOT_STAGED|next_boot_s=16'),
                               ('finish16', b'NORTH_ROOT_RESTORED|poll_s=64'),
                               ('root64', b'NORTH_ROOT_RESTORED|poll_s=64')):
            for rc, data, ok in [(0, marker, True), (1, marker, False), (0, marker + b'0', False), (0, b'', False)]:
                run.return_value = Mock(status_code=rc, std_out=data, std_err=b'')
                self.assertEqual(change_root_poll(self.provider, action, Mock()), ok)
            script = run.call_args.args[0]
            self.assertIn("$expected = 'KINGSLANDING'", script)
            self.assertLess(len(base64.b64encode(script.encode('utf-16-le'))), 8050)
            for guard in ('Group Policy', 'DC identity mismatch', 'Root marker mismatch', 'Expected the NORTH router peer'):
                self.assertLess(script.index(guard), script.index('Set-ItemProperty'))
            if action == 'prepare16':
                self.assertLess(script.index('New-ItemProperty'), script.index('MinPollInterval -Value 4'))
                self.assertLess(script.index('MinPollInterval -Value 4'), script.index('MaxPollInterval -Value 4'))
                self.assertNotIn('/config /update', script)
            else:
                self.assertIn("4/4','4/6','6/6", script)
                self.assertNotIn('PollInterval -Value 4', script)
                self.assertLess(script.index('/config /update'), script.index('Confirm-Poll 6'))
            self.assertLess(script.index('MaxPollInterval -Value 6'), script.index('MinPollInterval -Value 6'))
            self.assertLess(script.index('Confirm-Poll 6'), script.index('Remove-ItemProperty'))
            self.assertNotIn('Remove-ItemProperty -Path $owner -Name NorthPollTrial', script)
            for token in ('/resync', 'Restart-Service', 'Set-Date'):
                self.assertNotIn(token, script)
        run.reset_mock()
        self.assertFalse(change_root_poll(self.provider, 'root16', Mock()))
        self.provider.management_hosts['GOAD-DC01'] = DC['GOAD-DC02'][0]
        self.assertFalse(change_root_poll(self.provider, 'prepare16', Mock()))
        run.assert_not_called()

    @patch.dict(os.environ, ENV)
    def test_wrong_load_prevents_stop(self):
        source = ROOT / 'goad_nomad.py'
        node = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_dispatch_task')
        ns = dict(os=os, Log=Mock())
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
        goad = Mock()
        goad.lab_manager.get_current_instance_id.return_value = 'other'
        args = Mock(task='stop', lab='NORTH', instance=INSTANCE)
        self.assertEqual(ns['_dispatch_task'](goad, args), 1)
        goad.do_stop.assert_not_called()


class WrapperTests(unittest.TestCase):
    def test_cycle_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ('scripts', '.goad/.venv/bin', f'workspace/{INSTANCE}/provider'):
                (root / path).mkdir(parents=True)
            (root / f'workspace/{INSTANCE}/provider/.goad-nomad-mode').write_text('exercise')
            (root / '.goad/.venv/bin/python').symlink_to('/bin/true')
            (root / 'sudo').symlink_to('/bin/true')
            (root / 'git').symlink_to('/bin/true')
            script = 'scripts/north-dc-poll-trial.sh'
            shutil.copy(ROOT / script, root / script)
            (root / 'goad.sh').write_text("""
echo "$NORTH_POLL_TRIAL ${!#}" >> calls
[[ ${!#} == stop ]] && exit 0
root_poll=64
case "$NORTH_POLL_TRIAL" in
    prepare16) [[ $FORMAT != root16-stage ]] && echo 'NORTH_ROOT_STAGED|next_boot_s=16' ;;
    root16)
        [[ $FORMAT == root16-failed ]] && exit 7
        if [[ $FORMAT == root16-reverted ]]; then
            echo 'NORTH_ROOT_RESTORED|poll_s=64'
            exit 1
        fi
        [[ $FORMAT == root16-ignored ]] || root_poll=16
        [[ $FORMAT == root16-child ]] && POLL=16 ;;
    finish16|root64)
        [[ $FORMAT == root16-restore ]] && exit 1
        [[ $FORMAT != root16-unproven ]] && echo 'NORTH_ROOT_RESTORED|poll_s=64'
        [[ $FORMAT == root16-live ]] && root_poll=16 ;;
esac
if [[ $FORMAT == overlap-timeout ]]; then
    echo 'NORTH_ROOT_WAIT|local=2026-12-17T23:50:17|dispersion_s=8.007239|limit_s=6.0'
    echo 'NORTH_ROOT_GRACE|extra_s=207|gate_limit_s=507'
    echo 'NORTH: failed-start isolation cleanup completed'
    exit 1
fi
if [[ $NORTH_POLL_TRIAL == pair && $FORMAT == pair ||
      $NORTH_POLL_TRIAL == converge && $FORMAT != converge-no-pair ||
      $NORTH_POLL_TRIAL == overlap && $FORMAT != overlap-no-pair ||
      $NORTH_POLL_TRIAL == root16 && $FORMAT != root16-no-pair ]]; then
    echo '[+] NORTH_ROOT_PAIR|first=2026-12-17T09:03:38|second=2026-12-17T09:04:42|gate_s=55'
fi
if [[ $NORTH_POLL_TRIAL == converge && $FORMAT != converge-missing ||
      $NORTH_POLL_TRIAL == overlap && $FORMAT != overlap-no-dispersion ||
      $NORTH_POLL_TRIAL == root16 && $FORMAT != root16-no-dispersion ]]; then
    value=4.0068902
    [[ $FORMAT == converge-high ]] && value=6.0000001
    echo "[+] NORTH_ROOT_CONVERGED|dispersion_s=$value|limit_s=6.0 "
    if [[ $FORMAT == converge-duplicate ]]; then
        echo "[+] NORTH_ROOT_CONVERGED|dispersion_s=$value|limit_s=6.0"
    fi
fi
for dc in KINGSLANDING WINTERFELL; do
    v=6
    [[ $dc == KINGSLANDING && $NORTH_POLL_TRIAL == root16 ]] && v=4
    echo "NORTH_POLL_VERIFIED|$dc|$NORTH_POLL_TRIAL|min=$v|max=$v"
done
if [[ $NORTH_POLL_TRIAL == overlap || $NORTH_POLL_TRIAL == root16 ]]; then
    [[ $FORMAT != overlap-missing ]] && echo 'NORTH_MEMBER_OVERLAP|elapsed_s=204'
    [[ $FORMAT == overlap-early ]] && echo 'NORTH_MEMBERS_READY|elapsed_s=204'
    echo 'NORTH_POLL_TIMING|GOAD-SRV02|gate_s=37.1|elapsed_s=256.1'
    echo 'NORTH_POLL_TIMING|GOAD-WS01|gate_s=1.5|elapsed_s=258.8'
    [[ $FORMAT != overlap-early ]] && echo 'NORTH_MEMBERS_READY|elapsed_s=259.1'
    [[ $FORMAT != overlap-no-isolation && $FORMAT != root16-no-isolation ]] && echo 'NORTH_EXERCISE|stage=complete|elapsed_s=48'
fi
if [[ $FORMAT == wrapped ]]; then
    echo '[+] NORTH: GOAD-DC01 '
    echo 'KINGDOMS_DC_TIME_READY|acceptance=hold_converging|dispe'
    echo 'rsion_s=7.835342|poll_s=64 '
    echo '[+] GOAD Kingdoms: GOAD-DC01 AD dependency readiness proven'
    echo '[+] NORTH: GOAD-DC02 '
    echo 'KINGDOMS_DC_TIME_READY|acceptance=hold_converging|poll_'
    echo "s=$POLL|source_flags=8 "
elif [[ $FORMAT == missing ]]; then
    echo '[+] NORTH: GOAD-DC01 '
    echo 'KINGDOMS_DC_TIME_PENDING|poll_s=64'
    echo '[+] NORTH: GOAD-DC02 KINGDOMS_DC_TIME_READY|poll_s=64'
else
    echo "GOAD-DC01 KINGDOMS_DC_TIME_READY|acceptance=sync|poll_s=$root_poll"
    echo "GOAD-DC02 KINGDOMS_DC_TIME_READY|acceptance=sync|poll_s=$POLL|source_flags=8"
fi
echo 'segmented lab started and readiness verified'
exit "$FAIL"
""")
            (root / 'scripts/north-dc-time-startup-evidence.sh').write_text("""
d=$(mktemp -d "$HOME/Kingdoms-evidence/north-dc-time-startup-XXXXXXXX")
echo "[EVIDENCE] $d"
echo before > "$d/00-host-before.txt"
echo "[SAMPLE 001]"
echo COMPLETE_SAMPLES=1
""")
            for fail, poll, fmt, expected in [
                ('0', '64', 'plain', 0), ('1', '64', 'plain', 1), ('0', '128', 'plain', 1),
                ('0', '64', 'wrapped', 0), ('0', '128', 'wrapped', 1),
                ('0', '64|poll_s=128', 'wrapped', 1), ('0', '64', 'missing', 1),
                ('0', '64', 'pair', 0), ('0', '64', 'pair-missing', 1),
                ('1', '64', 'pair', 1),
                ('0', '64', 'converge', 0), ('0', '64', 'converge-missing', 1),
                ('0', '64', 'converge-high', 1), ('0', '64', 'converge-no-pair', 1),
                ('0', '64', 'converge-duplicate', 1), ('0', '128', 'converge', 1),
                ('1', '64', 'converge', 1), ('0', '64', 'converge-stopped', 0),
                ('0', '64', 'overlap', 0), ('0', '64', 'overlap-stopped', 0),
                ('0', '64', 'overlap-early', 1), ('0', '64', 'overlap-missing', 1),
                ('0', '64', 'overlap-no-isolation', 1), ('0', '64', 'overlap-no-pair', 1),
                ('0', '64', 'overlap-no-dispersion', 1), ('0', '128', 'overlap', 1),
                ('1', '64', 'overlap', 1), ('0', '64', 'overlap-timeout', 1),
                ('0', '64', 'root16', 0), ('0', '64', 'root16-stage', 1),
                ('0', '64', 'root16-ignored', 1), ('0', '64', 'root16-child', 1),
                ('0', '64', 'root16-failed', 7), ('0', '64', 'root16-restore', 1),
                ('0', '64', 'root16-reverted', 1),
                ('0', '64', 'root16-live', 1), ('0', '64', 'root16-unproven', 1),
                ('0', '64', 'root16-no-pair', 1), ('0', '64', 'root16-no-dispersion', 1),
                ('0', '64', 'root16-no-isolation', 1), ('0', '64', 'root64', 0),
            ]:
                env = dict(os.environ, PATH=tmp+':'+os.environ['PATH'], HOME=tmp,
                           FAIL=fail, POLL=poll, FORMAT=fmt)
                mode = fmt.split('-')[0] if fmt.startswith(('pair', 'converge', 'overlap', 'root16', 'root64')) else 'cold'
                action = 'cycle' if mode == 'cold' else mode + '-cycle'
                if fmt.endswith(('-stopped', '-timeout')) or mode == 'root64':
                    action = mode
                proc = subprocess.run(['bash', script, INSTANCE, action], cwd=tmp, env=env,
                                      capture_output=True, text=True, timeout=10)
                self.assertEqual(proc.returncode, expected, proc.stdout+proc.stderr)
                calls = (root / 'calls').read_text().splitlines()
                setup = 'apply' if mode == 'cold' else 'warm'
                expected_calls = [mode + ' start']
                if action.endswith('cycle'):
                    expected_calls = ([setup + ' start'] if fail == '1' else
                                      [setup + ' start', setup + ' stop'] + expected_calls)
                if mode == 'root16':
                    expected_calls = ['prepare16 start']
                    if fmt != 'root16-stage':
                        expected_calls += ['prepare16 stop', 'root16 start']
                        if fmt != 'root16-reverted':
                            expected_calls.append('finish16 start')
                self.assertEqual(calls, expected_calls, fmt)
                (root / 'calls').unlink()
                if fmt == 'overlap-timeout':
                    archive = proc.stdout.split('Evidence: ')[-1].splitlines()[0]
                    with tarfile.open(archive) as evidence:
                        summary = next(n for n in evidence.getnames() if n.endswith('/summary.txt'))
                        rows = evidence.extractfile(summary).read().decode()
                        for item in ('NORTH_ROOT_WAIT|', 'NORTH_ROOT_GRACE|', 'failed-start isolation', 'trial_rc=1'):
                            self.assertIn(item, rows)
                if not expected:
                    archive = proc.stdout.split('Evidence: ')[-1].strip()
                    with tarfile.open(archive) as evidence:
                        summary = next(n for n in evidence.getnames() if n.endswith('/summary.txt'))
                        rows = evidence.extractfile(summary).read().decode()
                        self.assertIn('GOAD-DC01 KINGDOMS_DC_TIME_READY|', rows)
                        if fmt == 'wrapped':
                            self.assertIn('dispersion_s=7.835342|poll_s=64', rows)
                        if mode in ('pair', 'converge', 'overlap'):
                            self.assertIn('NORTH_ROOT_PAIR|', rows)
                        if mode == 'overlap':
                            self.assertIn('NORTH_EXERCISE|stage=complete', rows)
                            self.assertIn('NORTH_MEMBER_OVERLAP|', rows)
                            if Path('/proc/stat').exists():
                                self.assertIn('host_boot_utc=', rows)
                        if mode in ('converge', 'overlap'):
                            self.assertIn('NORTH_ROOT_CONVERGED|dispersion_s=4.0068902', rows)
                        if mode == 'root16':
                            self.assertIn('NORTH_ROOT_RESTORED|poll_s=64', rows)
                            self.assertIn('DC01 reported 16s and DC02 reported 64s', rows)
                            self.assertIn('trial_rc=0', rows)
                        suffixes = ['summary.txt', mode + '-start.log']
                        if mode != 'root64':
                            suffixes.append('samples/00-host-before.txt')
                        for suffix in suffixes:
                            self.assertTrue(any(x.endswith(suffix) for x in evidence.getnames()))

    def test_isolation_timing_requires_success_and_only_appears_in_overlap(self):
        # Exercise the actual Bash transition with VM, route and sudo calls stubbed.
        source = (ROOT / 'scripts/lab-mode.sh').read_text().rsplit('main "$@"', 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.goad-nomad-mode').write_text('exercise')
            script = root / 'transition.sh'
            script.write_text(source + r"""
PROVIDER=$PWD
sudo() { return 0; }
verify_windows_layout() { return 0; }
apply_router_policy() { return 0; }
ensure_vm_nat_state() { return 0; }
prove_isolated_guest_ready() { echo "checked=$1"; }
verify_persistent_state() { [[ $FAIL != yes ]]; }
set_state() { echo "state=$1"; }
enter_exercise_mode
""")
            for mode, fail in [('overlap', 'no'), ('overlap', 'yes'), ('root16', 'no'),
                               ('root16', 'yes'), ('converge', 'no'), ('', 'no')]:
                env = dict(os.environ, GOAD_LAB_PROFILE='NORTH', NORTH_POLL_TRIAL=mode, FAIL=fail)
                proc = subprocess.run(['bash', str(script)], cwd=tmp, env=env, text=True,
                                      capture_output=True, timeout=5)
                self.assertEqual(proc.returncode == 0, fail == 'no', proc.stderr)
                lines = proc.stdout.splitlines()
                self.assertEqual([x.split('=')[1] for x in lines if x.startswith('checked=')],
                                 ['GOAD-DC02', 'GOAD-SRV02', 'GOAD-WS01', 'GOAD-DC02', 'GOAD-DC01'])
                stages = [x.split('|')[1].split('=')[1] for x in lines if x.startswith('NORTH_EXERCISE|')]
                expected = ['preflight', 'routing', 'GOAD-SRV02', 'GOAD-WS01', 'GOAD-DC02', 'GOAD-DC01']
                if fail == 'no':
                    expected.append('complete')
                self.assertEqual(stages, expected if mode in ('overlap', 'root16') else [])
