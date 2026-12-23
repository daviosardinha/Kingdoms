"""NORTH Phase 08 delegation fixture source contract; offline only."""
from pathlib import Path
import shutil
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "ansible/roles/phase08/delegation"
SCRIPT = ROLE / "files/dc02-delegation-fixture.ps1"
TASKS = ROLE / "tasks/main.yml"
DEFAULTS = ROLE / "defaults/main.yml"
PHASE01 = ROOT / "ansible/phase01.yml"
ONDEMAND = ROOT / "ansible/north-phase08-delegation.yml"
MANIFEST = ROOT / "playbooks.yml"
DOC = ROOT / "docs/north-phase08-delegation-fixture.md"
CONFIG = ROOT / "ad/NORTH/data/config.json"


class NorthPhase08DelegationSourceTests(unittest.TestCase):
    def test_fixture_role_and_documentation_exist(self):
        for path in (SCRIPT, TASKS, DEFAULTS, ONDEMAND, DOC):
            with self.subTest(path=path):
                self.assertTrue(path.is_file(), path)

    def test_powershell_script_parses(self):
        if not shutil.which("pwsh"):
            self.skipTest("pwsh required for PowerShell syntax checks")
        command = (
            "$tokens=$null; $errors=$null; "
            "[void][System.Management.Automation.Language.Parser]::ParseFile("
            f"'{SCRIPT}', [ref]$tokens, [ref]$errors); "
            "if ($errors.Count -gt 0) { "
            "$errors | ForEach-Object { Write-Output ('line ' + $_.Extent.StartLineNumber + ': ' + $_.Message) }; "
            "exit 1 }"
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fresh_install_hook_is_north_only_and_manifest_stays_21_plays(self):
        text = PHASE01.read_text(encoding="utf-8")
        self.assertIn("name: phase08/delegation", text)
        self.assertIn("north_delegation_action: apply", text)
        self.assertGreaterEqual(text.count("when: domain_name == 'NORTH'"), 10)
        playbooks = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(len(playbooks["NORTH"]), 21)
        self.assertEqual(
            playbooks["NORTH"],
            [play for play in playbooks["GOAD"] if play != "ad-trusts.yml"],
        )
        self.assertNotIn("north-phase08-delegation.yml", playbooks["NORTH"])
        self.assertNotIn("north-phase08-delegation.yml", playbooks["GOAD"])

    def test_phase01_hook_runs_only_on_dc02_after_laps_gmsa_hooks(self):
        plays = yaml.safe_load(PHASE01.read_text(encoding="utf-8"))
        fixture_plays = []
        laps_plays = []
        for play in plays:
            for task in play.get("tasks", []):
                include = task.get("ansible.builtin.include_role")
                if not include:
                    continue
                if include.get("name") == "phase08/delegation":
                    fixture_plays.append(play)
                if include.get("name") == "phase05_06/laps_gmsa":
                    laps_plays.append(play)
        self.assertEqual(len(fixture_plays), 1)
        self.assertEqual(fixture_plays[0]["hosts"], "dc02")
        self.assertTrue(
            any("ansible.builtin.include_vars" in task for task in fixture_plays[0]["tasks"])
        )
        self.assertLess(plays.index(laps_plays[-1]), plays.index(fixture_plays[0]))

    def test_role_is_pinned_to_dc02_north_admin_and_passes_only_action(self):
        tasks = TASKS.read_text(encoding="utf-8")
        defaults = DEFAULTS.read_text(encoding="utf-8")
        self.assertIn("north_delegation_action: validate", defaults)
        self.assertIn("inventory_hostname == 'dc02'", tasks)
        self.assertIn("north_delegation_action in ['apply', 'validate', 'remove']", tasks)
        self.assertIn("lookup('file', role_path + '/files/dc02-delegation-fixture.ps1')", tasks)
        self.assertIn('Action: "{{ north_delegation_action }}"', tasks)
        self.assertIn('become_user: "{{ admin_user }}@north.sevenkingdoms.local"', tasks)
        self.assertIn("no_log: true", tasks)
        self.assertIn("error_action: stop", tasks)

    def test_on_demand_playbook_requires_confirmation_for_changes(self):
        raw = ONDEMAND.read_text(encoding="utf-8")
        plays = yaml.safe_load(raw)
        self.assertEqual(len(plays), 1)
        self.assertEqual(plays[0]["hosts"], "dc02")
        self.assertEqual(plays[0]["vars"]["north_delegation_action"], "validate")
        self.assertFalse(plays[0]["vars"]["north_delegation_confirm"])
        self.assertIn("domain_name == 'NORTH'", raw)
        self.assertIn("north_delegation_action in ['validate', 'apply', 'remove']", raw)
        self.assertIn("north_delegation_action == 'validate' or (north_delegation_confirm | bool)", raw)
        self.assertIn("ad/NORTH/data/config.json", raw)
        self.assertIn("name: phase08/delegation", raw)

    def test_script_pins_north_targets_and_only_fixture_state(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "ValidateSet('apply', 'validate', 'remove')",
            "$domain = 'north.sevenkingdoms.local'",
            "$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'",
            "$dcFqdn = 'winterfell.north.sevenkingdoms.local'",
            "$ws01Name = 'WS01'",
            "$ws01Dn = 'CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local'",
            "$ws01Marker = 'Kingdoms NORTH Phase 08 delegation fixture; unconstrained=WS01'",
            "$targetName = 'WINTERFELL'",
            "$targetDn = 'CN=WINTERFELL,OU=Domain Controllers,DC=north,DC=sevenkingdoms,DC=local'",
            "$targetMarker = 'Kingdoms NORTH Phase 08 delegation fixture; rbcd-writer=arya.stark'",
            "$principalName = 'arya.stark'",
            "$principalDn = 'CN=arya.stark,CN=Users,DC=north,DC=sevenkingdoms,DC=local'",
            "$rbcdGuid = [Guid]'3f78c3e5-f79a-46bd-a0b8-9d18116ddc79'",
            "$trustedForDelegationBit = 0x80000",
            "$system.Name -ine 'WINTERFELL'",
            "$system.Domain -ine $domain",
            "$system.DomainRole -lt 4",
            "msDS-AllowedToActOnBehalfOfOtherIdentity",
            "$Ansible.CheckMode",
            "$Ansible.Changed",
            "WOULD_APPLY",
            "WOULD_REMOVE",
            "Set-ADComputer -Identity $ws01Name -TrustedForDelegation $true",
            "Set-ADComputer -Identity $ws01Name -TrustedForDelegation $false",
            "Set-ADObject -Identity $ws01Dn -Replace @{ description = $ws01Marker }",
            "Set-ADObject -Identity $ws01Dn -Clear description",
            "Set-ADObject -Identity $targetDn -Replace @{ description = $targetMarker }",
            "Set-ADObject -Identity $targetDn -Clear description",
            "Set-ADObject -Identity $targetDn -Replace @{ nTSecurityDescriptor = $securityDescriptor }",
            "New-Object -TypeName System.DirectoryServices.ActiveDirectoryAccessRule",
            "[System.DirectoryServices.ActiveDirectoryRights]::WriteProperty",
            "[System.DirectoryServices.ActiveDirectorySecurityInheritance]::None",
            "[Guid]::Empty",
            "RemoveAccessRuleSpecific",
            "GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier])",
            "NORTH_PHASE08_DELEGATION_WS01_UNCONSTRAINED=",
            "NORTH_PHASE08_DELEGATION_RBCD_ACL=",
            "NORTH_PHASE08_DELEGATION=PASS",
            "NORTH_PHASE08_DELEGATION_REMOVE=PASS",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("GenericAll", text)
        self.assertNotIn("GenericWrite", text)
        self.assertNotIn("TrustedToAuthForDelegation $true", text)
        self.assertNotIn("Set-ADObject -Identity $targetDn -Replace @{ 'msDS-AllowedToActOnBehalfOfOtherIdentity'", text)
        self.assertNotIn("New-ADComputer", text)
        self.assertNotIn("New-ADUser", text)
        self.assertNotIn("Remove-ADComputer", text)

    def test_script_uses_exact_ownership_guards_for_both_components(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "WS01 carries an unexpected description; refusing to modify it",
            "WS01 already has unconstrained delegation without the fixture ownership description; refusing to modify it",
            "WS01 has unconstrained delegation without the fixture ownership description; refusing to remove it",
            "WINTERFELL carries an unexpected description; refusing to modify it",
            "without the fixture ownership description; refusing to modify it",
            "without the fixture ownership description; refusing to remove them",
            "refusing to validate",
            "refusing to remove it",
            "WS01 did not converge to the NORTH Phase 08 unconstrained delegation fixture state",
            "WINTERFELL did not converge to the NORTH Phase 08 RBCD fixture state",
            "WINTERFELL RBCD fixture state remained after removal",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_existing_north_config_and_goad_material_are_untouched(self):
        config = CONFIG.read_text(encoding="utf-8")
        self.assertNotIn("NORTH_PHASE08_DELEGATION", config)
        self.assertNotIn("Kingdoms NORTH Phase 08", config)
        files = [
            ROOT / "ad/GOAD/scripts/unconstrained_delegation_user.ps1",
            ROOT / "ad/GOAD/scripts/constrained_delegation_use_any.ps1",
            ROOT / "ad/GOAD/scripts/constrained_delegation_kerb_only.ps1",
        ]
        for path in files:
            self.assertTrue(path.is_file(), path)
            self.assertNotIn("NORTH_PHASE08_DELEGATION", path.read_text(encoding="utf-8"))

    def test_documentation_records_scope_paths_and_evidence_boundary(self):
        text = DOC.read_text(encoding="utf-8")
        for fragment in (
            "north.sevenkingdoms.local",
            "WS01$",
            "WINTERFELL$",
            "arya.stark",
            "Needle",
            "3f78c3e5-f79a-46bd-a0b8-9d18116ddc79",
            "msDS-AllowedToActOnBehalfOfOtherIdentity",
            "TrustedForDelegation",
            "jon.snow",
            "CASTELBLACK$",
            "north-phase08-delegation.yml",
            "NORTH_PHASE08_DELEGATION=PASS",
            "NORTH_PHASE08_DELEGATION_REMOVE=PASS",
            "no network changes",
            "Evidence boundary",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
