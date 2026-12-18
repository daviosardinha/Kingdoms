"""Offline checks for explicitly managed polling. No WinRM or VMware required."""
import ast
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from goad.north_dc_polling import (
    DC, MEMBERS, change_root_poll, check_dc, installed_poll, poll_script, selected_action,
)

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = 'cd34fb-north-vmware'
ENV = {'NORTH_POLL_PROFILE': 'enable', 'NORTH_POLL_INSTANCE': INSTANCE}
ROOT_DC, CHILD = DC


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.p = Mock(lab_name='NORTH', path=f'/workspace/{INSTANCE}/provider',
                      goad_nomad_windows=[*DC, *MEMBERS],
                      management_hosts={**{k: v[0] for k, v in DC.items()}, **MEMBERS})
        self.p.get_runtime_mode.return_value = 'exercise'
        self.p._running_instance_vms.return_value = [*DC, *MEMBERS, 'GOAD-ROUTER']
        self.remote = self.p._lab_winrm_session.return_value.run_ps

    @patch.dict(os.environ, ENV, clear=True)
    def test_explicit_config_is_scoped_to_one_full_exercise_instance(self):
        self.assertEqual(selected_action(self.p, None), 'enable')
        self.assertRaises(ValueError, selected_action, self.p, CHILD)
        for name, value in [('lab_name', 'GOAD'), ('path', '/other/provider'), ('management_hosts', {})]:
            with patch.object(self.p, name, value):
                self.assertRaises(ValueError, selected_action, self.p, None)
        with patch.dict(os.environ, NORTH_POLL_PROFILE='unsupported'):
            self.assertRaises(ValueError, selected_action, self.p, None)
        self.p.get_runtime_mode.return_value = 'provisioning'
        self.assertRaises(ValueError, selected_action, self.p, None)

    def test_effective_proofs_require_exact_name_role_value_and_success(self):
        for dc, action, low, high in [
            (ROOT_DC, 'fixed16', 4, 4), (ROOT_DC, 'fixed64', 6, 6),
            (CHILD, 'fixed64', 6, 6), (CHILD, 'restore', 6, 10), (ROOT_DC, 'enroll64', 6, 6)
        ]:
            address, name, _, _ = DC[dc]
            marker = f'NORTH_POLL_VERIFIED|{name}|{action}|min={low}|max={high}'.encode()
            for rc, data, ok in [(0, marker, True), (1, marker, False), (0, b'', False),
                                 (0, marker + b'0', False), (0, marker.replace(name.encode(), b'other'), False)]:
                self.remote.return_value = Mock(status_code=rc, std_out=data, std_err=b'')
                self.assertEqual(check_dc(self.p, dc, address, action, Mock()), ok)
        self.assertRaises(ValueError, poll_script, CHILD, DC[CHILD][0], 'fixed16')
        self.assertRaises(ValueError, poll_script, ROOT_DC, DC[CHILD][0], 'enroll64')

    def test_profile_marker_distinct_from_interrupted_experiment(self):
        self.remote.return_value = Mock(status_code=0, std_out=b'NORTH_POLL_OWNER|KINGSLANDING|16')
        self.assertEqual(installed_poll(self.p, ROOT_DC, DC[ROOT_DC][0]), 16)
        probe = self.remote.call_args.args[0]
        check = poll_script(ROOT_DC, DC[ROOT_DC][0], 'fixed16')
        for script in (probe, check):
            self.assertIn('v2-KINGSLANDING-6-6', script)
            self.assertNotIn('v1-KINGSLANDING-6-6', script)
            for op in ('Set-ItemProperty', 'Remove-ItemProperty', 'New-Item', '/config /update'):
                self.assertNotIn(op, script)

    def test_guarded_writes_and_bounded_commands(self):
        for action in ('enroll64', 'restore', 'fixed64', 'fixed16', 'enable', 'root64'):
            if action in ('enable', 'root64'):
                token = ('NORTH_ROOT_ENABLED|next_boot_s=16' if action == 'enable'
                         else 'NORTH_ROOT_RESTORED|poll_s=64')
                for rc, value, ok in ((0, token, True), (1, token, False), (0, token+'0', False)):
                    self.remote.return_value = Mock(status_code=rc, std_out=value.encode(), std_err=b'')
                    self.assertEqual(change_root_poll(self.p, action, Mock()), ok)
                script = self.remote.call_args.args[0]
                self.assertLess(script.index('Expected the NORTH router peer'), script.index('Set-ItemProperty'))
                self.assertLess(script.index('MaxPollInterval -Value 6'), script.index('MinPollInterval -Value 6'))
                if action == 'enable':
                    self.assertLess(script.index('New-ItemProperty'), script.index('MinPollInterval -Value 4'))
                    self.assertLess(script.index('MinPollInterval -Value 4'), script.index('MaxPollInterval -Value 4'))
                    self.assertNotIn('/config /update', script)
                else:
                    self.assertIn("4/4','4/6','6/6", script)
                    self.assertIn('v1-KINGSLANDING-6-6', script)
                    self.assertNotIn('PollInterval -Value 4', script)
                    self.assertLess(script.index('Confirm-Poll 6'), script.index('Remove-ItemProperty'))
            else:
                script = poll_script(ROOT_DC, DC[ROOT_DC][0], action)
            if action.startswith('fixed'):
                self.assertNotIn('Set-ItemProperty', script)
                self.assertNotIn('/config /update', script)
            else:
                for guard in ('DomainRole', 'GetValueKind', 'Group Policy', 'Enrollment marker mismatch'):
                    self.assertLess(script.index(guard), script.index('Set-ItemProperty'))
            for op in ('/resync', '/rediscover', 'Restart-Service', 'Set-Date'):
                self.assertNotIn(op, script)
            self.assertLess(len(base64.b64encode(script.encode('utf-16-le'))), 8050, action)

    @patch.dict(os.environ, ENV, clear=True)
    def test_cli_must_load_the_requested_instance_and_reject_legacy_trial(self):
        source = ROOT / 'goad_nomad.py'
        fn = next(n for n in ast.parse(source.read_text()).body
                  if isinstance(n, ast.FunctionDef) and n.name == '_dispatch_task')
        ns = dict(os=os, Log=Mock())
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), 'exec'), ns)
        goad = Mock()
        goad.lab_manager.get_current_instance_id.return_value = 'other'
        args = SimpleNamespace(task='start', lab='NORTH', provider='vmware', instance=INSTANCE,
                               ansible_only=None, run_playbook=None)
        dispatch = ns['_dispatch_task']
        self.assertEqual(dispatch(goad, args), 1)
        goad.do_start.assert_not_called()
        goad.lab_manager.get_current_instance_id.return_value = INSTANCE
        with patch.dict(os.environ, NORTH_POLL_TRIAL='prepare16'):
            self.assertEqual(dispatch(goad, args), 1)
            goad.do_start.assert_not_called()
        args.task = 'stop'
        self.assertEqual(dispatch(goad, args), 1)
        goad.do_stop.assert_not_called()
        args.task = 'start'
        self.assertEqual(dispatch(goad, args), 0)
        goad.do_start.assert_called_once_with()

    def test_setup_command_requires_completion_and_action_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = 'scripts/north-dc-polling.sh'
            (root / 'scripts').mkdir()
            (root / 'sudo').symlink_to('/bin/true')
            provider = root / 'workspace' / INSTANCE / 'provider'
            provider.mkdir(parents=True)
            (provider / '.goad-nomad-mode').write_text('exercise')
            shutil.copy(ROOT / script, root / script)
            (root / 'goad.sh').write_text("""
echo "$NORTH_POLL_PROFILE $NORTH_POLL_INSTANCE $*" >> calls
[[ $CASE == missing ]] || echo 'NORTH_ROOT_ENABLED|next_boot_s=16'
[[ $CASE == incomplete ]] || echo 'segmented lab started and readiness verified'
[[ $CASE != failure ]]
""")
            for case in ('success', 'failure', 'missing', 'incomplete'):
                env = dict(PATH=tmp+':'+os.environ['PATH'], HOME=tmp, CASE=case)
                result = subprocess.run(['bash', script, INSTANCE, 'enable'], cwd=tmp,
                                        capture_output=True, env=env, timeout=5)
                self.assertEqual(result.returncode == 0, case == 'success', result.stderr)
            expected = f'enable {INSTANCE} -l NORTH -p vmware -i {INSTANCE} -t start'
            self.assertEqual((root / 'calls').read_text().splitlines(), [expected]*4)
