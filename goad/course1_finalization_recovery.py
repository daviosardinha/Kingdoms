"""Read-only, single-attempt NORTH final-isolation metadata recovery gate.

This does NOT mark any instance installed. It allows the existing strict native
runtime validator to run against the precise sixth clean install whose 21
playbooks passed but whose final mode-record guard failed. The normal
GOAD_NOMAD validate command alone promotes status after live checks pass.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

INSTANCE = "0da0a9-north-vmware"
ATTEMPT = "20261025T185129Z-e9bb62a88403"
PLAYBOOKS = (
    "build.yml", "ad-servers.yml", "ad-parent_domain.yml",
    "ad-child_domain.yml", "wait5m.yml", "ad-members.yml",
    "kingdoms-time-backoff.yml", "ad-data.yml", "ws01.yml",
    "ad-gmsa.yml", "laps.yml", "ad-relations.yml", "adcs.yml",
    "ad-acl.yml", "servers.yml", "security.yml", "kingdoms-health.yml",
    "vulnerabilities.yml", "phase01.yml", "ws01-lpe-install.yml",
    "kingdoms-health-final.yml",
)


class NorthFinalizationRecoveryBlocked(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise NorthFinalizationRecoveryBlocked(message)


def prove_north_finalization_recovery(instance: Path, provider: Path,
                                     metadata: dict) -> bool:
    """Prove the exact successful-provisioning/failed-isolation receipt.

    All checks are read-only. The installer status must remain unmodified until
    validate-north-runtime.sh independently proves every live acceptance gate.
    """
    require(
        instance.name == INSTANCE
        and provider == instance / "provider"
        and instance.is_dir() and not instance.is_symlink()
        and provider.is_dir() and not provider.is_symlink()
        and instance.resolve(strict=True) == instance
        and provider.resolve(strict=True) == provider,
        "Not the exact recovered sixth NORTH instance",
    )
    require(
        isinstance(metadata, dict)
        and (metadata.get("id"), metadata.get("lab"),
             metadata.get("provider"), metadata.get("status"))
        == (INSTANCE, "NORTH", "vmware", "ready for provisioning"),
        "Instance metadata is not the original pending NORTH installation",
    )
    mode = provider / ".goad-nomad-mode"
    require(
        mode.is_file() and not mode.is_symlink()
        and mode.read_text(encoding="utf-8").strip() == "exercise",
        "Exact instance is not recorded in exercise mode",
    )
    timing = instance / "install-timings"
    require(timing.is_dir() and not timing.is_symlink(),
            "NORTH installation evidence directory absent or unsafe")
    receipt = timing / (ATTEMPT + ".json")
    require(
        receipt.is_file() and not receipt.is_symlink()
        and receipt.stat().st_size <= 1048576,
        "Exact failed-finalization receipt absent or unsafe",
    )
    try:
        data = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise NorthFinalizationRecoveryBlocked(
            "Exact installation receipt is not readable JSON"
        ) from exc
    require(
        isinstance(data, dict)
        and (data.get("instance_id"), data.get("attempt_id"),
             data.get("status"), data.get("provider_success"))
        == (INSTANCE, ATTEMPT, "failed", True)
        and data.get("partial") is False,
        "Receipt is not the exact failed-after-provisioning attempt",
    )
    phases = data.get("ansible_phases")
    require(isinstance(phases, list) and bool(phases),
            "Missing recorded Ansible phase outcomes")
    require(all(isinstance(row, dict)
                and isinstance(row.get("label"), str)
                and row.get("outcome") in ("succeeded", "failed")
                for row in phases),
            "Invalid Ansible phase evidence")
    normal = [
        (row["label"], row["outcome"])
        for row in phases if row.get("kind") != "playbook_attempt"
    ]
    expected = [
        ("Provisioning management-plane preparation", "succeeded"),
        *((f"Playbook {name}", "succeeded") for name in PLAYBOOKS),
        ("Final exercise-mode transition", "failed"),
    ]
    require(normal == expected,
            "Receipt does not prove all 21 NORTH playbooks passed before final isolation")
    require(all(row["outcome"] == "succeeded"
                for row in phases if row.get("kind") == "playbook_attempt"),
            "Receipt contains an unsuccessful playbook attempt")
    return True



def prove_north_install_attempt(instance: Path, provider: Path,
                                metadata: dict, attempt: str) -> bool:
    """Authorize pending metadata for read-only proof, not status promotion."""
    require(
        re.fullmatch(r"[a-f0-9]{6}-north-vmware", instance.name) is not None
        and provider == instance / "provider"
        and instance.is_dir() and not instance.is_symlink()
        and provider.is_dir() and not provider.is_symlink()
        and instance.resolve(strict=True) == instance
        and provider.resolve(strict=True) == provider,
        "Active NORTH install path is not canonical",
    )
    require(
        isinstance(metadata, dict)
        and (metadata.get("id"), metadata.get("lab"),
             metadata.get("provider"), metadata.get("status"))
        == (instance.name, "NORTH", "vmware", "ready for provisioning"),
        "Active NORTH install metadata is not pending",
    )
    require(
        isinstance(attempt, str)
        and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", attempt)
        is not None,
        "Invalid NORTH install attempt identity",
    )
    mode = provider / ".goad-nomad-mode"
    require(mode.is_file() and not mode.is_symlink()
            and mode.read_text(encoding="utf-8").strip() == "exercise",
            "Active NORTH install is not isolated in exercise mode")
    timing = instance / "install-timings"
    require(timing.is_dir() and not timing.is_symlink()
            and timing.resolve(strict=True) == timing,
            "Active NORTH timing directory absent or unsafe")
    receipt = timing / (attempt + ".json")
    require(receipt.is_file() and not receipt.is_symlink()
            and receipt.stat().st_size <= 1048576,
            "Active NORTH receipt absent or unsafe")
    try:
        data = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise NorthFinalizationRecoveryBlocked(
            "Active NORTH receipt is not readable JSON"
        ) from exc
    require(
        isinstance(data, dict)
        and (data.get("schema_version"), data.get("instance_id"),
             data.get("attempt_id"), data.get("status"))
        == (1, instance.name, attempt, "ansible_running")
        and data.get("provider_success") is True
        and data.get("partial") is True,
        "Receipt does not describe the active full NORTH installation",
    )
    phases = data.get("ansible_phases")
    require(isinstance(phases, list) and all(
        isinstance(row, dict)
        and row.get("kind") in ("phase", "playbook_attempt")
        and isinstance(row.get("label"), str)
        and row.get("outcome") in ("succeeded", "failed")
        for row in phases
    ), "Invalid active NORTH Ansible phase evidence")
    expected = [
        ("Provisioning management-plane preparation", "succeeded"),
        *((f"Playbook {name}", "succeeded") for name in PLAYBOOKS),
        ("Final exercise-mode transition", "succeeded"),
    ]
    normal = [(row["label"], row["outcome"]) for row in phases
              if row["kind"] == "phase"]
    require(normal == expected,
            "Active receipt must prove all 21 NORTH playbooks and isolation")
    return True
