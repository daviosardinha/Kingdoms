"""Read-only W32Time status qualification for installed NORTH DCs.

English Windows status contract, matching the existing NORTH boxes.
16 seconds is the observed saturation value during the 2026-11-30
cold-start trace and the NTP reference algorithm MAXDISP. This is a
NORTH startup acceptance policy, not a claim that W32Time rejects all
such packets. No clock or policy modification is performed.
"""
from dataclasses import dataclass
import re
from datetime import datetime
import math
from typing import Optional


# NORTH startup policy, not a vendor-mandated accuracy target.
HOLD_MAX_PHASE_SECONDS = 1.0


@dataclass(frozen=True)
class DcTimeReadiness:
    ready: bool
    detail: str
    # Only a recent, signed child sample blocked solely by high dispersion
    # can qualify for more observation. This never grants readiness.
    retry_stamp: Optional[datetime] = None
    retry_poll: int = 0
    # Populated only on accepted readings. DC timestamps are guest local.
    sync_stamp: Optional[datetime] = None
    sync_age: float = 0.0
    poll_seconds: int = 0
    dispersion_seconds: Optional[float] = None


def evaluate_dc_time(machine, status):
    sources = {
        "GOAD-DC01": {"10.4.20.1", "10.4.20.1,0x8"},
        "GOAD-DC02": {"kingslanding.sevenkingdoms.local"},
    }

    def pending(reason):
        return DcTimeReadiness(False, reason)

    if machine not in sources:
        return pending("unknown_dc")
    fields = {}
    required = (
        "Source", "Leap Indicator", "Stratum", "Root Dispersion",
        "Last Successful Sync Time", "Poll Interval", "Phase Offset",
        "State Machine", "Last Sync Error", "Time since Last Good Sync Time",
    )
    if machine == "GOAD-DC02":
        required += ("Time Source Flags",)
    wanted = {name.casefold() for name in required}
    for line in status.splitlines():
        key, sep, value = line.partition(":")
        key = key.strip().casefold()
        if sep and key in wanted:
            if key in fields:
                return pending("duplicate_field=" + key)
            fields[key] = value.strip()
    missing = wanted - fields.keys()
    if missing:
        return pending("missing_fields=" + ",".join(sorted(missing)))

    def field(name):
        return fields[name.casefold()]

    def integer(name):
        # Windows includes nested "(S)" in its descriptive stratum suffix.
        # Match the entire numeric field and balanced one-level nesting.
        match = re.fullmatch(r"(\d+)(?:\s*\((?:[^()]|\([^()]*\))*\))?", field(name))
        if not match:
            raise ValueError(name)
        return int(match[1])

    def seconds(name):
        match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*s", field(name), re.I)
        if not match:
            raise ValueError(name)
        value = float(match[1])
        if not math.isfinite(value):
            raise ValueError(name)
        return value

    source = field("Source").rstrip(".").casefold()
    if source not in sources[machine]:
        return pending("source=" + source)
    try:
        leap = integer("Leap Indicator")
        stratum = integer("Stratum")
        state = integer("State Machine")
        error = integer("Last Sync Error")
        dispersion = seconds("Root Dispersion")
        phase = seconds("Phase Offset")
        age = seconds("Time since Last Good Sync Time")
        poll_match = re.fullmatch(r"(\d+)\s*\((\d+)\s*s\)", field("Poll Interval"), re.I)
        if not poll_match:
            raise ValueError("Poll Interval")
        exponent, poll = map(int, poll_match.groups())
        if not 0 <= exponent <= 17 or poll != 2 ** exponent:
            raise ValueError("Poll Interval")
        stamp = field("Last Successful Sync Time")
        # NORTH Windows images use en-US local date/time; never accept an
        # empty/unspecified or malformed last-success timestamp.
        parsed = False
        for pattern in ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S"):
            try:
                sample_time = datetime.strptime(stamp, pattern)
                parsed = True
                break
            except ValueError:
                pass
        if not parsed:
            raise ValueError("Last Successful Sync Time")
        flags = integer("Time Source Flags") if machine == "GOAD-DC02" else 0
    except (ValueError, OverflowError) as exc:
        return pending("invalid_status=" + str(exc))

    detail = (f"source={source}|leap={leap}|stratum={stratum}|state={state}"
              f"|last_error={error}|dispersion_s={dispersion:.6f}"
              f"|phase_s={phase:.6f}|sync_age_s={age:.3f}|poll_s={poll}")
    if machine == "GOAD-DC02":
        detail += f"|source_flags={flags}"
    if leap != 0 or not 1 <= stratum <= 15 or state not in (1, 2) or error != 0:
        return pending("clock_not_synchronized|" + detail)
    # Two current poll intervals is an explicit lab freshness criterion,
    # allowing one missed poll; it is not a Windows protocol requirement.
    if not 0 <= age <= 2 * poll:
        return pending("sample_not_recent|" + detail)
    if machine == "GOAD-DC02" and (
        flags != 8 or not re.fullmatch(r"8\s*\(SignatureAuthenticated\s*\)",
                                     field("Time Source Flags"), re.I)
    ):
        return pending("domain_time_not_signature_authenticated|" + detail)
    if not 0 <= dispersion < 16:
        if (machine == "GOAD-DC02" and dispersion >= 16 and age <= poll
                and abs(phase) <= HOLD_MAX_PHASE_SECONDS):
            return DcTimeReadiness(False, "dispersion_saturated|" + detail,
                                   sample_time, poll)
        return pending("dispersion_saturated|" + detail)
    # HOLD is active phase correction (MS-W32T section 2.2.7), not
    # oscillator holdover. On 2026-12-02 DC01 received fresh valid samples
    # while correcting +0.926998s to +0.111660s within the 300s budget.
    # Requiring 100ms prevented startup despite active clock correction.
    # A one-second bound is a NORTH engineering choice for AD startup,
    # not a Windows guarantee or a high-accuracy time specification.
    # Preserve the one-poll freshness and all common quality checks.
    if state == 1:
        if abs(phase) > HOLD_MAX_PHASE_SECONDS:
            return pending("hold_phase_not_converged|" + detail)
        if age > poll:
            return pending("hold_sample_not_recent|" + detail)
    acceptance = "hold_converging" if state == 1 else "sync"
    return DcTimeReadiness(True, f"acceptance={acceptance}|" + detail,
                           sync_stamp=sample_time, sync_age=age, poll_seconds=poll,
                           dispersion_seconds=dispersion)
