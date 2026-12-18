"""NORTH DC status parser regressions, using the observed English format."""
import unittest
from goad.course1_dc_time_readiness import evaluate_dc_time

HEALTHY = """Leap Indicator: 0(no warning)
Stratum: 5 (secondary reference - syncd by (S)NTP)
Precision: -23 (119.209ns per tick)
Root Delay: 0.0312344s
Root Dispersion: 0.1706147s
ReferenceId: 0x0A04140A (source IP:  10.4.20.10)
Last Successful Sync Time: 11/30/2026 12:43:27 PM
Source: kingslanding.sevenkingdoms.local
Poll Interval: 8 (256s)
Phase Offset: 0.0980832s
ClockRate: 0.0156241s
State Machine: 2 (Sync)
Time Source Flags: 8 (SignatureAuthenticated )
Server Role: 64 (Time Service)
Last Sync Error: 0 (The command completed successfully.)
Time since Last Good Sync Time: 71.4939711s
KINGDOMS_INSTALLED_AD_READY
"""


class DcTimeReadinessTests(unittest.TestCase):
    def child(self, status):
        return evaluate_dc_time("GOAD-DC02", status)

    def test_observed_healthy_child(self):
        result = self.child(HEALTHY)
        self.assertTrue(result.ready, result.detail)
        self.assertIn("stratum=5", result.detail)
        self.assertEqual(result.dispersion_seconds, 0.1706147)

    def test_small_offset_cannot_override_child_dispersion(self):
        status = (HEALTHY.replace("0.1706147", "16.0511383").replace("0.0980832", "-0.002075")
                  .replace("8 (256s)", "6 (64s)").replace("71.4939711", "62.978"))
        result = self.child(status)
        self.assertFalse(result.ready)
        self.assertIn("dispersion_saturated", result.detail)
        self.assertIsNone(result.dispersion_seconds)
        self.assertEqual(result.retry_poll, 64)

    def test_root_accepts_exact_router_forms_without_domain_signature(self):
        for peer in ("10.4.20.1", "10.4.20.1,0x8"):
            with self.subTest(peer=peer):
                status = HEALTHY.replace("kingslanding.sevenkingdoms.local", peer)
                status = status.replace("8 (SignatureAuthenticated )", "0 (None)")
                self.assertTrue(evaluate_dc_time("GOAD-DC01", status).ready)

    def test_wrong_source_rejected_for_both_roles(self):
        self.assertFalse(self.child(HEALTHY.replace("kingslanding.sevenkingdoms.local", "Local CMOS Clock")).ready)
        self.assertFalse(evaluate_dc_time("GOAD-DC01", HEALTHY.replace("kingslanding.sevenkingdoms.local", "10.4.20.10")).ready)

    def test_saturated_dispersion_blocks_until_observed_convergence(self):
        for value in ("16.0000000", "16.000001", "-1"):
            with self.subTest(value=value):
                self.assertIn("dispersion_saturated", self.child(HEALTHY.replace("0.1706147", value)).detail)
        for value in ("1.195846", "8.612213"):
            self.assertTrue(self.child(HEALTHY.replace("0.1706147", value)).ready)

    def test_native_unsynchronized_states_and_error(self):
        for old, new in (("0(no warning)", "3(not synchronized)"),
                         ("Stratum: 5", "Stratum: 0"),
                         ("Stratum: 5", "Stratum: 16"),
                         ("2 (Sync)", "3 (Spike)"),
                         ("Last Sync Error: 0", "Last Sync Error: 1")):
            with self.subTest(new=new):
                result = self.child(HEALTHY.replace(old, new))
                self.assertFalse(result.ready)
                self.assertIn("clock_not_synchronized", result.detail)

    def test_observed_root_hold_at_timeout_is_ready(self):
        status = (HEALTHY.replace("kingslanding.sevenkingdoms.local", "10.4.20.1,0x8")
                  .replace("Stratum: 5", "Stratum: 4")
                  .replace("2 (Sync)", "1 (Hold)")
                  .replace("0.1706147", "0.322906")
                  .replace("0.0980832", "-0.023558")
                  .replace("71.4939711", "67.983")
                  .replace("8 (256s)", "7 (128s)"))
        result = evaluate_dc_time("GOAD-DC01", status)
        self.assertTrue(result.ready, result.detail)
        self.assertIn("acceptance=hold_converging", result.detail)

    def test_hold_phase_limit_is_symmetric(self):
        status = HEALTHY.replace("2 (Sync)", "1 (Hold)")
        for phase in ("1.0", "-1.0", "0.0", "0.100001", "-0.285458"):
            with self.subTest(phase=phase):
                result = self.child(status.replace("0.0980832", phase))
                self.assertTrue(result.ready, result.detail)
        for phase in ("1.000001", "-1.000001", "2.0", "-2.0"):
            with self.subTest(phase=phase):
                result = self.child(status.replace("0.0980832", phase))
                self.assertFalse(result.ready)
                self.assertIn("hold_phase_not_converged", result.detail)

    def test_dec02_fresh_root_hold_trace_is_accepted(self):
        # Reconstruct the reported fields, retaining the existing fixture
        # for status fields not emitted in the lifecycle log.
        root = (HEALTHY.replace("kingslanding.sevenkingdoms.local", "10.4.20.1,0x8")
                .replace("2 (Sync)", "1 (Hold)"))
        for phase, dispersion, age, poll in (
            ("0.926998", "8.777042", "11.543", "6 (64s)"),
            ("0.111660", "4.378828", "66.939", "7 (128s)"),
        ):
            with self.subTest(phase=phase):
                status = (root.replace("0.0980832", phase)
                          .replace("0.1706147", dispersion)
                          .replace("71.4939711", age)
                          .replace("8 (256s)", poll))
                result = evaluate_dc_time("GOAD-DC01", status)
                self.assertTrue(result.ready, result.detail)
                self.assertIn("acceptance=hold_converging", result.detail)

    def test_subsecond_hold_still_requires_quality_and_authentication(self):
        status = (HEALTHY.replace("2 (Sync)", "1 (Hold)")
                  .replace("0.0980832", "0.926998"))
        self.assertTrue(self.child(status).ready)
        for old, new, reason in (
            ("71.4939711", "257", "hold_sample_not_recent"),
            ("0.1706147", "16.000000", "dispersion_saturated"),
            ("8 (SignatureAuthenticated )", "0 (None)", "domain_time_not_signature_authenticated"),
            ("Last Sync Error: 0", "Last Sync Error: 1", "clock_not_synchronized"),
            ("kingslanding.sevenkingdoms.local", "Local CMOS Clock", "source="),
        ):
            with self.subTest(reason=reason):
                result = self.child(status.replace(old, new))
                self.assertFalse(result.ready)
                self.assertIn(reason, result.detail)

    def test_hold_requires_sample_within_one_poll(self):
        status = HEALTHY.replace("2 (Sync)", "1 (Hold)")
        self.assertTrue(self.child(status.replace("71.4939711", "256")).ready)
        result = self.child(status.replace("71.4939711", "257"))
        self.assertFalse(result.ready)
        self.assertIn("hold_sample_not_recent", result.detail)

    def test_hold_never_bypasses_common_time_contract(self):
        status = HEALTHY.replace("2 (Sync)", "1 (Hold)")
        for old, new in (("0.1706147", "16.000000"),
                         ("0(no warning)", "3(not synchronized)"),
                         ("Stratum: 5", "Stratum: 0"),
                         ("Last Sync Error: 0", "Last Sync Error: 1"),
                         ("8 (SignatureAuthenticated )", "0 (None)"),
                         ("kingslanding.sevenkingdoms.local", "Local CMOS Clock"),
                         ("71.4939711", "-1")):
            with self.subTest(new=new):
                self.assertFalse(self.child(status.replace(old, new)).ready)

    def test_sample_freshness_relative_to_current_poll(self):
        self.assertTrue(self.child(HEALTHY.replace("71.4939711", "512")).ready)
        self.assertIn("sample_not_recent", self.child(HEALTHY.replace("71.4939711", "513")).detail)
        self.assertFalse(self.child(HEALTHY.replace("71.4939711", "-1")).ready)

    def test_child_requires_observed_domain_signature(self):
        for value in ("0 (None)", "2 (Authenticated)", "8 (Unknown)"):
            result = self.child(HEALTHY.replace("8 (SignatureAuthenticated )", value))
            self.assertFalse(result.ready)
            self.assertIn("domain_time_not_signature_authenticated", result.detail)

    def test_nested_stratum_description_does_not_accept_malformed_fields(self):
        old = "5 (secondary reference - syncd by (S)NTP)"
        for value in ("5 (secondary reference - syncd by (S)NTP",
                      "5 (description))", "5 (description) trailing", "5.5"):
            with self.subTest(value=value):
                result = self.child(HEALTHY.replace(old, value))
                self.assertFalse(result.ready)
                self.assertEqual(result.detail, "invalid_status=Stratum")

    def test_missing_duplicate_and_malformed_status_fail_closed(self):
        for status in (HEALTHY.replace("State Machine: 2 (Sync)\n", ""),
                       HEALTHY + "Source: Local CMOS Clock\n",
                       HEALTHY.replace("8 (256s)", "8 (64s)"),
                       HEALTHY.replace("11/30/2026 12:43:27 PM", "unspecified"),
                       HEALTHY.replace("0.0980832s", "NaN"),
                       ""):
            with self.subTest(status=status[:80]):
                self.assertFalse(self.child(status).ready)


if __name__ == "__main__":
    unittest.main()
