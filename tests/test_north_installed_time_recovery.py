"""Offline tests for the NORTH installed member time-only recovery."""
import ast
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

PATH = Path(__file__).resolve().parents[1] / "goad/provider/vagrant/vmware_kingdoms.py"


def reply(stdout="", stderr="", code=0):
    return SimpleNamespace(status_code=code, std_out=stdout.encode(), std_err=stderr.encode())


PENDING = reply("KINGDOMS_INSTALLED_TIME_PENDING|source=Local CMOS Clock|expected=winterfell.north.sevenkingdoms.local")
READY = reply("KINGDOMS_INSTALLED_AD_READY")
REQUESTED = reply("KINGDOMS_INSTALLED_TIME_REDISCOVER_REQUESTED|rc=0")


class InstalledTimeRecoveryTests(unittest.TestCase):
    def run_probe(self, replies, profile="NORTH", machine="GOAD-SRV02", timeout=300,
                  fixed_poll=False, root_power_on=None, require_root_convergence=False,
                  expected_poll=None):
        tree = ast.parse(PATH.read_text())
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                      and n.name == "_wait_installed_ad_ready")
        self.clock = clock = [0]
        fake_time = SimpleNamespace(monotonic=lambda: clock[0],
                                    sleep=lambda n: clock.__setitem__(0, clock[0] + n))
        namespace = dict(time=fake_time, Log=Mock())
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(PATH), "exec"), namespace)
        obj = Mock()
        obj.lab_name = profile
        run = obj._lab_winrm_session.return_value.run_ps
        run.side_effect = replies
        ok = namespace[method.name](obj, machine, "10.4.10.22", timeout, fixed_poll=fixed_poll,
                                    root_power_on=root_power_on,
                                    require_root_convergence=require_root_convergence,
                                    expected_poll=expected_poll)
        self.log = namespace["Log"]
        return ok, [c.args[0] for c in run.call_args_list]

    @staticmethod
    def root_sample(stamp, age="3.0", dispersion="0.1706147"):
        from test_north_dc_time_readiness import HEALTHY
        return reply(HEALTHY.replace("kingslanding.sevenkingdoms.local", "10.4.20.1,0x8")
                     .replace("12:43:27", stamp).replace("71.4939711", age)
                     .replace("8 (256s)", "6 (64s)").replace("0.1706147", dispersion))

    def test_convergence_waits_for_a_new_low_dispersion_sync_when_required(self):
        opts = dict(machine="GOAD-DC01", root_power_on=-70, timeout=30)
        samples = [self.root_sample(t, dispersion=d) for t, d in (
            ("01:00:43", "8.1844064"), ("01:01:47", "8.1844064"),
            ("01:02:51", "8.1844064"), ("01:03:55", "0.8570018"))]
        for enabled, count in [(False, 2), (True, 4)]:
            ok, scripts = self.run_probe(samples, require_root_convergence=enabled, **opts)
            self.assertTrue(ok)
            self.assertEqual(len(scripts), count)
            self.assertFalse(any("/resync" in s or "/config" in s for s in scripts))
        proof = [c.args[0] for c in self.log.success.call_args_list]
        self.assertIn("NORTH_ROOT_CONVERGED|dispersion_s=0.8570018|limit_s=6.0", proof)
        self.assertEqual(sum("NORTH_ROOT_WAIT|" in c.args[0] for c in self.log.info.call_args_list), 2)

    def test_convergence_keeps_fast_boot_second_sync(self):
        for initial, second in (("8.1825958", "4.0068902"), ("8.1081673", "3.9602076")):
            with self.subTest(initial=initial):
                samples = [self.root_sample("12:43:27", dispersion=initial),
                           self.root_sample("12:44:31", dispersion=second)]
                ok, scripts = self.run_probe(samples, machine="GOAD-DC01", root_power_on=-70,
                                             timeout=15, require_root_convergence=True)
                self.assertTrue(ok)
                self.assertEqual(len(scripts), 2)

    def test_root16_requires_two_fresh_16s_observations_and_low_dispersion(self):
        def short(t, age="3.0", value="1.2"):
            raw = self.root_sample(t, age, value).std_out.decode()
            return reply(raw.replace("6 (64s)", "4 (16s)"))

        opts = dict(machine="GOAD-DC01", root_power_on=-70, timeout=15,
                    require_root_convergence=True, expected_poll=16)
        first = short("12:43:27", value="8.1")
        second = short("12:43:43", value="6.0000001")
        third = short("12:43:59")
        ok, scripts = self.run_probe([first, second, third], **opts)
        self.assertTrue(ok)
        self.assertEqual(len(scripts), 3)
        self.assertFalse(any("/resync" in s or "/config" in s for s in scripts))
        for bad in (short("12:43:43", age="16.01"), self.root_sample("12:43:43"),
                    short("12:43:26"), READY, OSError("down")):
            self.assertFalse(self.run_probe([first, bad, third], **opts)[0])
        self.assertFalse(self.run_probe([first, second, short("12:43:43")], **opts)[0])
        self.assertFalse(self.run_probe([first, second, third], **dict(opts, expected_poll=None))[0])

    def test_short_poll_cannot_apply_to_child_or_unpaired_root(self):
        for machine, start, convergence in (("GOAD-DC02", None, False), ("GOAD-DC01", None, False),
                                            ("GOAD-DC01", -70, False)):
            self.assertEqual(self.run_probe([READY], machine=machine, expected_poll=16,
                                            root_power_on=start, require_root_convergence=convergence),
                             (False, []))

    def test_restore_waits_for_actual_64s_status(self):
        raw = self.root_sample("12:43:27").std_out.decode()
        fast = reply(raw.replace("6 (64s)", "4 (16s)"))
        opts = dict(machine="GOAD-DC01", timeout=10, expected_poll=64)
        self.assertFalse(self.run_probe([fast, fast], **opts)[0])
        self.assertTrue(self.run_probe([fast, reply(raw)], **opts)[0])

    def test_convergence_compares_unrounded_value_and_ignores_rereads(self):
        opts = dict(machine="GOAD-DC01", root_power_on=-70, timeout=15,
                    require_root_convergence=True)
        first = self.root_sample("12:43:27", dispersion="4.0")
        second = self.root_sample("12:44:31", dispersion="6.0000001")
        same = self.root_sample("12:44:31", dispersion="6.0")
        self.assertFalse(self.run_probe([first, second, same], **opts)[0])
        self.assertTrue(self.run_probe([first, same], **opts)[0])
        self.assertFalse(self.run_probe([first]*3, **opts)[0])

    def test_convergence_control_no_deadline_extension_or_fallback(self):
        opts = dict(machine="GOAD-DC01", root_power_on=-70, timeout=300,
                    require_root_convergence=True)
        high = self.root_sample("12:44:31", dispersion="8.1844064")
        low = self.root_sample("12:45:35", dispersion="0.857")
        ok, calls = self.run_probe([self.root_sample("12:43:27")] + [high]*59 + [low], **opts)
        self.assertFalse(ok)
        self.assertEqual(len(calls), 60)
        self.log.success.assert_not_called()
        for bad in (OSError("lost"), self.root_sample("12:44:30"), READY,
                    self.root_sample("12:44:32", age="65.0")):
            with self.subTest(bad=str(bad)):
                opts["timeout"] = 20
                self.assertFalse(self.run_probe([self.root_sample("12:43:27"), high, bad, low], **opts)[0])

    def stalled_root(self, second, dispersion="8.0072390"):
        # 18 Dec. Gate opened about 7s after the first sync. The first
        # five distinct timestamps had identical dispersion.
        index, age = divmod(second + 7, 64)
        stamp = datetime(2026, 12, 17, 23, 46, 1) + timedelta(seconds=index * 64)
        return self.root_sample(stamp.strftime("%I:%M:%S"), str(age), dispersion)

    def run_stalled_root(self, replies, budget=540):
        return self.run_probe(replies, machine="GOAD-DC01", root_power_on=-70,
                              timeout=budget, require_root_convergence=True)

    def test_sixth_or_eighth_qualified_root_sync_can_finish_in_spare_time(self):
        for at in (315, 445):
            with self.subTest(at=at):
                samples = [self.stalled_root(t) for t in range(0, at, 5)]
                samples.append(self.stalled_root(at, "0.857"))
                ok, scripts = self.run_stalled_root(samples)
                self.assertTrue(ok)
                self.assertEqual(len(scripts), len(samples))
                self.assertFalse(any("/resync" in s or "/config" in s for s in scripts))
                self.log.info.assert_any_call("NORTH_ROOT_GRACE|extra_s=207|gate_limit_s=507")

    def test_root_grace_cannot_slide_or_exceed_available_budget(self):
        samples = [self.stalled_root(t) for t in range(0, 550, 5)]
        for budget, limit in ((300, 300), (315, 315), (481, 481), (540, 507)):
            with self.subTest(budget=budget):
                ok, _ = self.run_stalled_root(samples, budget)
                self.assertFalse(ok)
                self.assertEqual(self.clock[0], limit)
                self.log.success.assert_not_called()

    def test_repeated_timestamps_never_renew_root_grace(self):
        first, second = self.stalled_root(0), self.stalled_root(60)
        for history, expected in (([first] + [second] * 100, 300),
                                  ([self.stalled_root(t) for t in range(0, 300, 5)]
                                   + [self.stalled_root(295)] * 45, 330)):
            ok, _ = self.run_stalled_root(history)
            self.assertFalse(ok)
            self.assertEqual(self.clock[0], expected)

    def test_root_grace_requires_continuous_ad_time_and_transport_proof(self):
        samples = [self.stalled_root(t) for t in range(0, 300, 5)]
        late = self.stalled_root(315, "0.87")
        for bad in (OSError("lost"), READY, self.stalled_root(60),
                    self.root_sample("11:51:21", age="65"),
                    reply(late.std_out.decode().replace("10.4.20.1,0x8", "Local CMOS Clock")),
                    reply(late.std_out.decode().replace("6 (64s)", "7 (128s)")),
                    reply(late.std_out.decode().replace("KINGDOMS_INSTALLED_AD_READY", ""))):
            for count in (59, 60):
                with self.subTest(count=count, bad=str(bad)):
                    ok, scripts = self.run_stalled_root(samples[:count] + [bad, late])
                    self.assertFalse(ok)
                    self.assertEqual(len(scripts), count + 1)

    def test_root_probe_straddling_deadline_uses_only_preexisting_grace(self):
        def replies(_):
            t = self.clock[0]
            if t == 295:
                self.clock[0] = 301
                return self.stalled_root(301)
            return self.stalled_root(t, "0.857" if t >= 315 else "8.0072390")

        for budget, expected in ((300, False), (301, False), (345, True)):
            self.assertEqual(self.run_stalled_root(replies, budget)[0], expected)

    def test_convergence_requires_the_paired_north_root(self):
        for profile, machine, start in (("NORTH", "GOAD-DC02", 0), ("GOAD", "GOAD-DC01", 0),
                                        ("NORTH", "GOAD-DC01", None)):
            self.assertEqual(self.run_probe([READY], profile, machine, root_power_on=start,
                                            require_root_convergence=True), (False, []))

    def test_root_pair_requires_advance_and_leaves_normal_start_unchanged(self):
        first = self.root_sample("12:43:27", "61.0")
        second = self.root_sample("12:44:31")
        opts = dict(machine="GOAD-DC01", timeout=15, root_power_on=-65)
        ok, scripts = self.run_probe([first, first, second], **opts)
        self.assertTrue(ok)
        self.assertEqual(len(scripts), 3)
        self.assertFalse(any("/resync" in s or "/config" in s for s in scripts))
        self.assertFalse(self.run_probe([first]*3 + [second], **opts)[0])
        self.assertTrue(self.run_probe([first], machine="GOAD-DC01")[0])

    def test_root_pair_breaks_on_lost_or_regressing_proof(self):
        first = self.root_sample("12:43:27")
        second = self.root_sample("12:44:31")
        for bad in (OSError("lost transport"), READY, self.root_sample("12:42:23"),
                    self.root_sample("12:44:30", "65.0"),
                    reply(first.std_out.decode().replace("10.4.20.1,0x8", "Local CMOS Clock")),
                    reply(first.std_out.decode().replace("6 (64s)", "7 (128s)")),
                    reply(first.std_out.decode().replace("KINGDOMS_INSTALLED_AD_READY", ""))):
            with self.subTest(bad=str(bad)):
                ok, _ = self.run_probe([first, bad, second], machine="GOAD-DC01",
                                       root_power_on=-70, timeout=15)
                self.assertFalse(ok)

    def test_pre_power_sample_cannot_seed_pair(self):
        ok, _ = self.run_probe([self.root_sample("12:43:27", "60.0"),
                                self.root_sample("12:44:31")], machine="GOAD-DC01",
                               root_power_on=-30, timeout=10)
        self.assertFalse(ok)

    def test_ready_has_no_recovery(self):
        ok, scripts = self.run_probe([READY])
        self.assertTrue(ok)
        self.assertNotIn("/resync", scripts[0])
        self.assertIn("Last Sync Error:", scripts[0])
        self.assertIn("SignatureAuthenticated", scripts[0])

    def test_one_recovery_after_three_time_only_probes(self):
        ok, scripts = self.run_probe([PENDING]*3 + [REQUESTED, PENDING, READY])
        self.assertTrue(ok)
        self.assertEqual(sum("/resync /rediscover /nowait" in s for s in scripts), 1)
        recovery = scripts[3]
        for marker in ("Resolve-DnsName", "Test-ComputerSecureChannel", "/sc_query:", "/timeserv /force", "NT5DS"):
            self.assertLess(recovery.index(marker), recovery.index("/resync"))
        self.assertNotIn("Restart-Service", recovery)
        self.assertNotIn("/config", recovery)

    def test_transport_failure_breaks_consecutive_time_failures(self):
        ok, scripts = self.run_probe([PENDING, PENDING, OSError("timeout"), PENDING, READY])
        self.assertTrue(ok)
        self.assertFalse(any("/resync" in s for s in scripts))

    def test_identity_failure_breaks_consecutive_time_failures(self):
        ok, scripts = self.run_probe([PENDING, PENDING, reply(stderr="trust failed", code=1), PENDING, READY])
        self.assertTrue(ok)
        self.assertFalse(any("/resync" in s for s in scripts))

    def test_ambiguous_request_is_not_replayed(self):
        ok, scripts = self.run_probe([PENDING]*3 + [OSError("lost response")] + [PENDING]*4 + [READY])
        self.assertTrue(ok)
        self.assertEqual(sum("/resync" in s for s in scripts), 1)

    def test_recovery_request_is_not_readiness(self):
        ok, scripts = self.run_probe([PENDING]*3 + [REQUESTED] + [PENDING]*56)
        self.assertFalse(ok)
        self.assertEqual(len(scripts), 60)
        self.assertEqual(sum("/resync" in s for s in scripts), 1)

    def test_insufficient_budget_does_not_trigger_recovery(self):
        ok, scripts = self.run_probe([PENDING]*4, timeout=20)
        self.assertFalse(ok)
        self.assertFalse(any("/resync" in s for s in scripts))

    def test_other_profile_unchanged(self):
        for profile, machine in [("GOAD", "GOAD-SRV02"), ("GOAD", "GOAD-DC02")]:
            ok, scripts = self.run_probe([READY], profile, machine)
            self.assertTrue(ok)
            self.assertNotIn("KINGDOMS_INSTALLED_TIME_PENDING", scripts[0])
            self.assertNotIn("/resync", scripts[0])

    def test_north_dc_status_must_converge_before_readiness(self):
        from test_north_dc_time_readiness import HEALTHY
        for machine, peer in (("GOAD-DC02", "kingslanding.sevenkingdoms.local"),
                              ("GOAD-DC01", "10.4.20.1,0x8")):
            status = HEALTHY.replace("kingslanding.sevenkingdoms.local", peer)
            pending = status.replace("0.1706147", "16.0000000")
            ok, scripts = self.run_probe([reply(pending), reply(status)], "NORTH", machine)
            self.assertTrue(ok)
            self.assertEqual(len(scripts), 2)
            self.assertIn("/query /status /verbose", scripts[0])
            self.assertNotIn("/resync", scripts[0])

    def test_north_dc_hold_converges_without_clock_mutation(self):
        from test_north_dc_time_readiness import HEALTHY
        for machine, peer in (("GOAD-DC02", "kingslanding.sevenkingdoms.local"),
                              ("GOAD-DC01", "10.4.20.1,0x8")):
            status = HEALTHY.replace("kingslanding.sevenkingdoms.local", peer).replace("2 (Sync)", "1 (Hold)")
            pending = status.replace("0.0980832", "-1.285458")
            ok, scripts = self.run_probe([reply(pending), reply(status)], "NORTH", machine)
            self.assertTrue(ok)
            self.assertEqual(len(scripts), 2)
            for script in scripts:
                self.assertNotIn("/resync", script)
                self.assertNotIn("Restart-Service", script)

    def test_fresh_root_hold_trace_does_not_exhaust_start_budget(self):
        from test_north_dc_time_readiness import HEALTHY
        status = (HEALTHY.replace("kingslanding.sevenkingdoms.local", "10.4.20.1,0x8")
                  .replace("2 (Sync)", "1 (Hold)")
                  .replace("0.0980832", "0.926998")
                  .replace("0.1706147", "8.777042")
                  .replace("71.4939711", "11.543")
                  .replace("8 (256s)", "6 (64s)"))
        ok, scripts = self.run_probe([reply(status)], "NORTH", "GOAD-DC01")
        self.assertTrue(ok)
        self.assertEqual(len(scripts), 1)
        self.assertNotIn("/resync", scripts[0])
        self.assertNotIn("Restart-Service", scripts[0])

    def test_north_dc_marker_alone_is_not_time_readiness(self):
        ok, scripts = self.run_probe([READY]*4, "NORTH", "GOAD-DC02", timeout=20)
        self.assertFalse(ok)
        self.assertEqual(len(scripts), 4)

    @staticmethod
    def child_sample(minute, dispersion="16.093843", phase="-0.029568"):
        from test_north_dc_time_readiness import HEALTHY
        # Reconstruct the December 17 HOLD trace. Successful sync times
        # advance independently of our five-second readiness checks.
        return reply(HEALTHY.replace("2 (Sync)", "1 (Hold)")
                     .replace("0.1706147", dispersion)
                     .replace("0.0980832", phase)
                     .replace("71.4939711", "61.588")
                     .replace("8 (256s)", "7 (128s)")
                     .replace("12:43:27", f"12:{minute:02d}:27"))

    def test_child_can_converge_after_normal_wait(self):
        samples = [self.child_sample(i // 24) for i in range(65)]
        samples.append(self.child_sample(6, dispersion="0.044087"))
        ok, scripts = self.run_probe(samples, machine="GOAD-DC02", timeout=600)
        self.assertTrue(ok)
        self.assertEqual(len(scripts), 66)
        self.assertFalse(any("/resync" in s or "Restart-Service" in s for s in scripts))

    def test_fixed_poll_retains_grace_but_uses_real_poll_for_freshness(self):
        def sample(i, dispersion="16.096981", age="60.0"):
            raw = self.child_sample(i // 12, dispersion).std_out.decode()
            return reply(raw.replace("7 (128s)", "6 (64s)").replace("61.588", age))

        history = [sample(i) for i in range(96)]
        ready = sample(96, "0.170559")
        for fixed, expected in ((False, False), (True, True)):
            ok, _ = self.run_probe(history + [ready], machine="GOAD-DC02",
                                   timeout=600, fixed_poll=fixed)
            self.assertEqual(ok, expected)
        for bad in (sample(61, age="65"), OSError("timeout")):
            ok, _ = self.run_probe(history[:61] + [bad, ready], machine="GOAD-DC02",
                                   timeout=600, fixed_poll=True)
            self.assertFalse(ok)

    def test_child_grace_cannot_slide_or_exceed_available_time(self):
        for budget, probes in ((300, 60), (315, 63), (600, 115)):
            with self.subTest(budget=budget):
                samples = [self.child_sample(i // 24) for i in range(125)]
                ok, scripts = self.run_probe(samples, machine="GOAD-DC02", timeout=budget)
                self.assertFalse(ok)
                self.assertEqual(len(scripts), probes)

    def test_no_grace_for_static_or_unqualified_child(self):
        from test_north_dc_time_readiness import HEALTHY
        bad = self.child_sample(5).std_out.decode()
        for failure in (self.child_sample(0), self.child_sample(5, phase="1.1"),
                        self.child_sample(5, dispersion="-1"),
                        reply(bad.replace("61.588", "129.0")),
                        reply(bad.replace("8 (SignatureAuthenticated )", "0 (None)")),
                        reply(bad.replace("kingslanding.sevenkingdoms.local", "Local CMOS Clock")),
                        reply(bad.replace("Last Sync Error: 0", "Last Sync Error: 1")),
                        READY, OSError("transport")):
            with self.subTest(failure=failure):
                samples = [self.child_sample(i // 24) for i in range(59)]
                ok, scripts = self.run_probe(samples + [failure, reply(HEALTHY)],
                                             machine="GOAD-DC02", timeout=600)
                self.assertFalse(ok)
                self.assertEqual(len(scripts), 60)

    def test_grace_stops_on_loss_of_ad_or_time_proof(self):
        from test_north_dc_time_readiness import HEALTHY
        for failure in (READY, OSError("transport"), self.child_sample(4, phase="2.0")):
            samples = [self.child_sample(i // 24) for i in range(60)]
            ok, scripts = self.run_probe(samples + [failure, reply(HEALTHY)],
                                         machine="GOAD-DC02", timeout=600)
            self.assertFalse(ok)
            self.assertEqual(len(scripts), 61)

    def test_no_grace_if_sync_stamp_never_changes(self):
        from test_north_dc_time_readiness import HEALTHY
        ok, scripts = self.run_probe([self.child_sample(0)] * 60 + [reply(HEALTHY)],
                                     machine="GOAD-DC02", timeout=600)
        self.assertFalse(ok)
        self.assertEqual(len(scripts), 60)

    def test_child_budget_reserves_time_for_members_and_stops_before_them(self):
        tree = ast.parse(PATH.read_text())
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                      and n.name == "_start_existing_instance")
        for profile, elapsed, budget in (("NORTH", 0, 600), ("NORTH", 220, 500),
                                         ("NORTH", 450, 300), ("GOAD", 0, 300)):
            with self.subTest(profile=profile, elapsed=elapsed):
                clock = [0]
                namespace = dict(time=SimpleNamespace(monotonic=lambda: clock[0]),
                                 Log=Mock(), subprocess=Mock())
                exec(compile(ast.Module(body=[method], type_ignores=[]), str(PATH), "exec"), namespace)
                obj = Mock()
                obj.lab_name = profile
                obj.get_runtime_mode.return_value = "exercise"
                obj.goad_nomad_windows = ["GOAD-DC01", "GOAD-DC02", "GOAD-SRV02", "GOAD-WS01"]
                obj.management_hosts = {name: name for name in obj.goad_nomad_windows}
                obj._running_instance_vms.return_value = obj.goad_nomad_windows[:2]

                def check(machine, host, timeout):
                    if machine == "GOAD-DC01":
                        clock[0] += elapsed
                        return True
                    return False

                obj._wait_installed_ad_ready.side_effect = check
                self.assertFalse(namespace[method.name](obj))
                obj._wait_installed_ad_ready.assert_called_with("GOAD-DC02", "GOAD-DC02",
                                                               timeout=budget)
                namespace["subprocess"].run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
