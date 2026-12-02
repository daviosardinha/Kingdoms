"""Offline tests for the NORTH installed member time-only recovery."""
import ast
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
    def run_probe(self, replies, profile="NORTH", machine="GOAD-SRV02", timeout=300):
        tree = ast.parse(PATH.read_text())
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                      and n.name == "_wait_installed_ad_ready")
        clock = [0]
        fake_time = SimpleNamespace(monotonic=lambda: clock[0],
                                    sleep=lambda n: clock.__setitem__(0, clock[0] + n))
        namespace = dict(time=fake_time, Log=Mock())
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(PATH), "exec"), namespace)
        obj = Mock()
        obj.lab_name = profile
        run = obj._lab_winrm_session.return_value.run_ps
        run.side_effect = replies
        ok = namespace[method.name](obj, machine, "10.4.10.22", timeout)
        return ok, [c.args[0] for c in run.call_args_list]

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


if __name__ == "__main__":
    unittest.main()
