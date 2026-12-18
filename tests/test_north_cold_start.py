"""Simulate the installed NORTH start on a fake clock. No live VM calls."""
import ast
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from goad.north_dc_poll_trial import DC, installed_poll_owned

SOURCE = Path(__file__).resolve().parents[1] / 'goad/provider/vagrant/vmware_kingdoms.py'
INSTANCE = 'cd34fb-north-vmware'
ROOT, CHILD = DC
SERVER, CLIENT = 'GOAD-SRV02', 'GOAD-WS01'
ROSTER = [ROOT, CHILD, SERVER, CLIENT]
HOSTS = {ROOT: DC[ROOT][0], CHILD: DC[CHILD][0], SERVER: '10.4.10.22', CLIENT: '10.4.10.31'}


class InstalledColdStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        method = next(n for n in ast.walk(ast.parse(SOURCE.read_text()))
                      if isinstance(n, ast.FunctionDef) and n.name == '_start_existing_instance')
        cls.code = compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), 'exec')

    def setUp(self):
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.now = 10
        self.events = []
        self.owners = {ROOT: 'managed', CHILD: 'managed'}
        self.verified = {ROOT: True, CHILD: True}
        self.p = p = Mock(lab_name='NORTH', path=f'/workspace/{INSTANCE}/provider',
                           goad_nomad_windows=ROSTER.copy(), management_hosts=HOSTS.copy())
        p.get_runtime_mode.return_value = 'exercise'
        p._running_instance_vms.return_value = []
        p._vmx_path.side_effect = lambda name: name + '.vmx'
        p._lab_winrm_session.side_effect = self.session
        p._wait_installed_ad_ready.side_effect = self.ready
        p._wait_lab_winrm_ready.side_effect = lambda name, *a, **k: self.record('transport', name)
        p._enable_provisioning_routes.side_effect = lambda: self.record('route', None)
        self.proc = Mock()
        self.proc.run.side_effect = self.power
        self.log = Mock()
        ns = dict(time=SimpleNamespace(monotonic=lambda: self.now), Log=self.log, subprocess=self.proc)
        exec(self.code, ns)
        self.start = ns['_start_existing_instance']

    def record(self, action, machine):
        self.events.append((action, machine))
        return True

    def power(self, command, **kwargs):
        self.record('power', command[-2].removesuffix('.vmx'))
        return SimpleNamespace(returncode=0)

    def ready(self, machine, host, **kwargs):
        return self.record('ready', machine)

    def session(self, host):
        machine = next(k for k, v in HOSTS.items() if host == v)
        name = DC[machine][1]

        def run(script):
            if 'NORTH_POLL_OWNER|' in script:
                self.record('owner', machine)
                result = self.owners[machine]
                if isinstance(result, Exception):
                    raise result
                data = f'NORTH_POLL_OWNER|{name}|{result}'
            elif 'NORTH_ROOT_STAGED|' in script or 'NORTH_ROOT_RESTORED|' in script:
                self.assertEqual(machine, ROOT)
                action = script.split("'")[1]
                self.record('change', action)
                data = ('NORTH_ROOT_STAGED|next_boot_s=16' if action == 'prepare16'
                        else 'NORTH_ROOT_RESTORED|poll_s=64')
            else:
                self.record('verified', machine)
                action = script.split("'")[1]
                value = 4 if action == 'root16' and machine == ROOT else 6
                data = f'NORTH_POLL_VERIFIED|{name}|{action}|min={value}|max={value}' if self.verified[machine] else ''
            return SimpleNamespace(status_code=0, std_out=data.encode(), std_err=b'')
        return SimpleNamespace(run_ps=run)

    def test_normal_cold_start_honours_owned_settings(self):
        self.assertTrue(self.start(self.p))
        calls = self.p._wait_installed_ad_ready.call_args_list
        self.assertEqual(calls[0].kwargs, dict(timeout=540, root_power_on=10, require_root_convergence=True))
        self.assertEqual(calls[1].kwargs, dict(timeout=600, fixed_poll=True))
        self.assertLess(self.events.index(('verified', ROOT)), self.events.index(('power', CHILD)))
        self.assertLess(self.events.index(('verified', CHILD)), self.events.index(('power', SERVER)))
        self.assertLess(self.events.index(('power', CLIENT)), self.events.index(('transport', SERVER)))
        self.assertTrue(any('NORTH_MEMBERS_READY' in c.args[0] for c in self.log.success.call_args_list))

    def test_no_enrollment_preserves_native_time_gates(self):
        self.owners = {ROOT: 'absent', CHILD: 'absent'}
        self.assertTrue(self.start(self.p))
        self.assertFalse(any(action == 'verified' for action, _ in self.events))
        self.assertLess(self.events.index(('ready', SERVER)), self.events.index(('power', CLIENT)))
        self.assertEqual([c.kwargs for c in self.p._wait_installed_ad_ready.call_args_list],
                         [dict(timeout=t) for t in (300, 600, 300, 300)])

    def test_malformed_or_unavailable_owner_never_releases_child(self):
        for marker in ('', 'bad', 'managed\nNORTH_POLL_OWNER|KINGSLANDING|absent', OSError('down')):
            with self.subTest(marker=marker):
                self.events.clear()
                self.owners[ROOT] = marker
                self.assertFalse(self.start(self.p))
                self.assertNotIn(('power', CHILD), self.events)

    def test_partial_enrollment_or_wrong_effective_settings_block_dependents(self):
        for root, child in (('absent', 'managed'), ('managed', 'absent')):
            self.owners = {ROOT: root, CHILD: child}
            self.assertFalse(self.start(self.p))
            self.assertNotIn(('power', SERVER), self.events)
        self.owners = {ROOT: 'managed', CHILD: 'managed'}
        for bad, blocked in [(ROOT, CHILD), (CHILD, SERVER)]:
            self.verified = {key: key != bad for key in DC}
            self.events.clear()
            self.assertFalse(self.start(self.p))
            self.assertNotIn(('power', blocked), self.events)

    def test_probe_is_read_only_and_refuses_bad_endpoint_or_return_code(self):
        self.p._lab_winrm_session.side_effect = None
        run = self.p._lab_winrm_session.return_value.run_ps
        run.return_value = Mock(status_code=1, std_out=b'NORTH_POLL_OWNER|KINGSLANDING|managed')
        with self.assertRaises(ValueError):
            installed_poll_owned(self.p, ROOT, HOSTS[ROOT])
        for token in ('Set-', 'New-', 'Remove-', 'w32tm', 'Restart-'):
            self.assertNotIn(token, run.call_args.args[0])
        with self.assertRaises(ValueError):
            installed_poll_owned(self.p, ROOT, HOSTS[CHILD])
        self.assertEqual(run.call_count, 1)

    def test_retry_with_only_router_and_root_up_keeps_convergence_proof(self):
        self.p._running_instance_vms.return_value = ['GOAD-ROUTER', ROOT]
        self.p._wait_installed_ad_ready.side_effect = [False]
        self.assertFalse(self.start(self.p))
        self.assertIn(('owner', ROOT), self.events)
        self.p._wait_installed_ad_ready.assert_called_once_with(
            ROOT, HOSTS[ROOT], timeout=540, root_power_on=10, require_root_convergence=True)
        self.proc.run.assert_not_called()

    def test_slow_winrm_reduces_root_allowance_before_downstream_stages(self):
        self.enable_overlap()
        for elapsed, budget in ((60, 480), (225, 315), (260, 300)):
            with self.subTest(elapsed=elapsed):
                def slow_winrm(*args, **kwargs):
                    self.now += elapsed
                    return True
                self.p._wait_lab_winrm_ready.side_effect = slow_winrm
                self.p._wait_installed_ad_ready.side_effect = [False]
                self.assertFalse(self.start(self.p))
                self.assertEqual(self.p._wait_installed_ad_ready.call_args.kwargs['timeout'], budget)
                self.assertNotIn(('power', CHILD), self.events)

    def test_no_discovery_if_child_already_running_or_outside_full_exercise_start(self):
        for profile, mode, target, running in [
            ('GOAD', 'exercise', None, []), ('NORTH', 'provisioning', None, []),
            ('NORTH', 'exercise', CLIENT, []), ('NORTH', 'exercise', None, ROSTER),
            ('NORTH', 'exercise', None, [ROOT, CHILD])]:
            self.p.lab_name = profile
            self.p.get_runtime_mode.return_value = mode
            self.p._running_instance_vms.return_value = running
            self.assertTrue(self.start(self.p, target))
            self.p._lab_winrm_session.assert_not_called()

    def enable_overlap(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='overlap')

    def test_normal_cold_start_matches_explicit_overlap_order(self):
        self.assertTrue(self.start(self.p))
        default = self.events.copy()
        self.events.clear()
        self.enable_overlap()
        self.assertTrue(self.start(self.p))
        self.assertEqual(self.events, default)

    def test_partial_start_other_roster_or_nonstandard_endpoints_remain_sequential(self):
        for running, hosts, roster in (
                ([ROOT], HOSTS, ROSTER), ([], {**HOSTS, CLIENT: 'other'}, ROSTER),
                ([], HOSTS, ROSTER + ['GOAD-EXTRA'])):
            with self.subTest(running=running, hosts=hosts, roster=roster):
                self.p._running_instance_vms.return_value = running
                self.p.management_hosts = hosts
                self.p.goad_nomad_windows = roster
                self.events.clear()
                self.assertTrue(self.start(self.p))
                self.assertLess(self.events.index(('ready', SERVER)), self.events.index(('power', CLIENT)))

    def test_default_does_not_start_members_after_late_controller_proof(self):
        def late(host):
            session = self.session(host)
            if host == HOSTS[CHILD]:
                self.now += 450
            return session
        self.p._lab_winrm_session.side_effect = late
        self.assertFalse(self.start(self.p))
        self.assertNotIn(('power', SERVER), self.events)
        self.assertNotIn(('power', CLIENT), self.events)

    def test_overlap_preserves_each_dc_and_member_proof(self):
        self.enable_overlap()
        self.assertTrue(self.start(self.p))
        self.assertEqual(self.events, [
            ('route', None),
            ('power', ROOT), ('route', None), ('transport', ROOT), ('owner', ROOT),
            ('ready', ROOT), ('verified', ROOT),
            ('power', CHILD), ('route', None), ('transport', CHILD), ('owner', CHILD),
            ('ready', CHILD), ('verified', CHILD),
            ('power', SERVER), ('route', None), ('power', CLIENT), ('route', None),
            ('transport', SERVER), ('ready', SERVER), ('transport', CLIENT), ('ready', CLIENT),
            ('route', None)])
        calls = self.p._wait_installed_ad_ready.call_args_list
        self.assertEqual(calls[0].kwargs, dict(timeout=540, root_power_on=10, require_root_convergence=True))
        self.assertEqual(calls[1].kwargs, dict(timeout=600, fixed_poll=True))
        self.assertEqual([c.args[0] for c in self.p._ensure_installed_member_time_policy.call_args_list],
                         [SERVER, CLIENT])

    def test_root16_stages_only_after_warm_verification_and_restores_before_recheck(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='prepare16')
        self.p._running_instance_vms.return_value = ROSTER + ['GOAD-ROUTER']
        self.verified[CHILD] = False
        self.assertFalse(self.start(self.p))
        self.assertNotIn(('change', 'prepare16'), self.events)
        self.verified[CHILD] = True
        self.assertTrue(self.start(self.p))
        self.assertEqual(self.events[-1], ('change', 'prepare16'))
        self.assertIn(('ready', CLIENT), self.events)
        self.events.clear()
        os.environ['NORTH_POLL_TRIAL'] = 'finish16'
        self.assertTrue(self.start(self.p))
        self.assertLess(self.events.index(('change', 'finish16')), self.events.index(('ready', ROOT)))
        self.proc.run.assert_not_called()

    def test_root16_cold_measurement_keeps_child_on_64_and_preserves_overlap(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='root16')
        self.assertTrue(self.start(self.p))
        calls = self.p._wait_installed_ad_ready.call_args_list
        self.assertEqual(calls[0].kwargs, dict(timeout=540, root_power_on=10,
                                              require_root_convergence=True, expected_poll=16))
        self.assertEqual(calls[1].kwargs, dict(timeout=600, fixed_poll=True, expected_poll=64))
        self.assertLess(self.events.index(('verified', ROOT)), self.events.index(('power', CHILD)))
        self.assertLess(self.events.index(('verified', CHILD)), self.events.index(('power', SERVER)))
        self.assertLess(self.events.index(('power', CLIENT)), self.events.index(('transport', SERVER)))
        self.assertFalse(any(action == 'change' for action, _ in self.events))

    def test_root16_missing_enrollment_or_wrong_proof_blocks_child(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='root16')
        for owner, verified in [('absent', True), ('managed', False)]:
            self.owners[ROOT], self.verified[ROOT] = owner, verified
            self.assertFalse(self.start(self.p))
            self.assertNotIn(('power', CHILD), self.events)
            self.assertEqual(('change', 'finish16') in self.events, owner == 'managed')

    def test_controller_timeout_restores_staged_setting_and_still_fails(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='root16')
        for failed, blocked in ((ROOT, CHILD), (CHILD, SERVER)):
            self.events.clear()
            self.p._wait_installed_ad_ready.side_effect = lambda name, *a, **k: name != failed
            self.assertFalse(self.start(self.p))
            self.assertIn(('change', 'finish16'), self.events)
            self.assertNotIn(('power', blocked), self.events)

    def test_root16_auto_restore_never_starts_missing_guests(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='finish16')
        partial = ['GOAD-ROUTER', ROOT]
        self.p._running_instance_vms.return_value = partial
        self.assertFalse(self.start(self.p))
        self.p._bring_up_router.assert_not_called()
        self.p._running_instance_vms.side_effect = [ROSTER + ['GOAD-ROUTER'], partial]
        self.assertFalse(self.start(self.p))
        self.proc.run.assert_not_called()
        self.assertNotIn(('change', 'finish16'), self.events)

    def test_root64_manual_recovery_rechecks_before_child_boot(self):
        os.environ.update(NORTH_POLL_INSTANCE=INSTANCE, NORTH_POLL_TRIAL='root64')
        self.p._running_instance_vms.return_value = ['GOAD-ROUTER', ROOT]
        self.assertTrue(self.start(self.p))
        self.assertLess(self.events.index(('change', 'root64')), self.events.index(('owner', ROOT)))
        self.assertLess(self.events.index(('verified', ROOT)), self.events.index(('power', CHILD)))
        self.assertTrue(self.p._wait_installed_ad_ready.call_args_list[0].kwargs['require_root_convergence'])

    def test_overlap_refuses_unmanaged_or_unverified_controller(self):
        self.enable_overlap()
        for machine, blocked in ((ROOT, CHILD), (CHILD, SERVER)):
            for kind in ('owner', 'verified'):
                with self.subTest(machine=machine, kind=kind):
                    self.events.clear()
                    self.owners[machine] = 'absent' if kind == 'owner' else 'managed'
                    self.verified[machine] = kind != 'verified'
                    self.assertFalse(self.start(self.p))
                    self.assertNotIn(('power', blocked), self.events)
                    self.verified[machine] = True

    def test_overlap_requires_full_cold_instance_and_exact_roster(self):
        self.enable_overlap()
        self.assertFalse(self.start(self.p, CLIENT))
        self.p._running_instance_vms.return_value = [SERVER]
        self.assertFalse(self.start(self.p))
        self.p._running_instance_vms.return_value = []
        self.p.management_hosts[CLIENT] = HOSTS[SERVER]
        self.assertFalse(self.start(self.p))
        self.p.management_hosts[CLIENT] = HOSTS[CLIENT]
        self.p.goad_nomad_windows.remove(CLIENT)
        self.assertFalse(self.start(self.p))
        self.proc.run.assert_not_called()

    def test_overlap_stops_before_next_power_on_if_route_fails(self):
        self.enable_overlap()
        self.p._enable_provisioning_routes.side_effect = [True, True, True, False]
        self.assertFalse(self.start(self.p))
        self.assertIn(('power', SERVER), self.events)
        self.assertNotIn(('power', CLIENT), self.events)

    def test_overlap_no_success_after_failed_member_power_or_readiness(self):
        self.enable_overlap()
        for failure in ('power', 'transport', 'policy', 'ready', 'route'):
            with self.subTest(failure=failure):
                self.proc.run.side_effect = lambda cmd, **kw: SimpleNamespace(
                    returncode=int(failure == 'power' and cmd[-2] == CLIENT + '.vmx'))
                self.p._wait_lab_winrm_ready.side_effect = lambda name, *a, **k: not (
                    failure == 'transport' and name == CLIENT)
                self.p._wait_installed_ad_ready.side_effect = lambda name, *a, **k: not (
                    failure == 'ready' and name == SERVER)
                self.p._ensure_installed_member_time_policy.side_effect = lambda name, *a: not (
                    failure == 'policy' and name == SERVER)
                self.p._enable_provisioning_routes.side_effect = [True]*5 + [failure != 'route']
                self.assertFalse(self.start(self.p))
                self.assertFalse(any('NORTH_MEMBERS_READY' in c.args[0] for c in self.log.success.call_args_list))

    def test_overlap_does_not_spend_a_second_startup_budget(self):
        self.enable_overlap()
        def slow_power(cmd, **kwargs):
            result = self.power(cmd, **kwargs)
            if cmd[-2] == SERVER + '.vmx':
                self.now += 900
            return result
        self.proc.run.side_effect = slow_power
        self.assertFalse(self.start(self.p))
        self.assertNotIn(('power', CLIENT), self.events)
