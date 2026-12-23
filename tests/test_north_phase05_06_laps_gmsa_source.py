"""NORTH Phase 05/06 LAPS + gMSA fixture source contract; offline only."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "ansible/roles/phase05_06/laps_gmsa"
FILES = ROLE / "files"
SCHEMA_SCRIPT = FILES / "ws01-schema.ps1"
KDS_SCRIPT = FILES / "dc02-kds.ps1"
DIRECTORY_SCRIPT = FILES / "dc02-directory.ps1"
WORKSTATION_SCRIPT = FILES / "ws01-workstation.ps1"
TASKS = ROLE / "tasks/main.yml"
SCHEMA_TASKS = ROLE / "tasks/schema.yml"
DIRECTORY_TASKS = ROLE / "tasks/directory.yml"
WORKSTATION_TASKS = ROLE / "tasks/workstation.yml"
DEFAULTS = ROLE / "defaults/main.yml"
PHASE01 = ROOT / "ansible/phase01.yml"
ONDEMAND = ROOT / "ansible/north-phase05-06-laps-gmsa.yml"
MANIFEST = ROOT / "playbooks.yml"
DOC = ROOT / "docs/north-phase05-06-laps-gmsa-fixture.md"
CONFIG = ROOT / "ad/NORTH/data/config.json"


class NorthPhase0506LapsGmsaSourceTests(unittest.TestCase):
    def test_fixture_role_and_documentation_exist(self):
        for path in (
            SCHEMA_SCRIPT,
            KDS_SCRIPT,
            DIRECTORY_SCRIPT,
            WORKSTATION_SCRIPT,
            TASKS,
            SCHEMA_TASKS,
            DIRECTORY_TASKS,
            WORKSTATION_TASKS,
            DEFAULTS,
            ONDEMAND,
            DOC,
        ):
            with self.subTest(path=path):
                self.assertTrue(path.is_file(), path)

    def test_powershell_scripts_parse(self):
        if not shutil.which("pwsh"):
            self.skipTest("pwsh required for PowerShell syntax checks")
        files = [SCHEMA_SCRIPT, KDS_SCRIPT, DIRECTORY_SCRIPT, WORKSTATION_SCRIPT]
        command = (
            "$failed = $false; foreach ($f in @("
            + ",".join("'" + str(path) + "'" for path in files)
            + ")) { $tokens = $null; $errors = $null; "
            "[void][System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$tokens, [ref]$errors); "
            "if ($errors.Count -gt 0) { $failed = $true; $errors | ForEach-Object { "
            "Write-Output ($f + ': line ' + $_.Extent.StartLineNumber + ': ' + $_.Message) } } }; "
            "if ($failed) { exit 1 }"
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fresh_install_hooks_are_north_only_and_phased_in_existing_phase01(self):
        text = PHASE01.read_text(encoding="utf-8")
        self.assertIn("name: phase05_06/gpp", text)
        self.assertIn("north_gpp_action: apply", text)
        self.assertEqual(text.count("name: phase05_06/laps_gmsa"), 3)
        for phase in ("schema", "directory", "workstation"):
            self.assertIn(f"north_laps_gmsa_phase: {phase}", text)
        self.assertEqual(text.count("north_laps_gmsa_action: apply"), 3)
        self.assertIn("domain_name in ['GOAD', 'NORTH']", text)
        self.assertIn('file: "../ad/{{ domain_name }}/data/config.json"', text)
        self.assertGreaterEqual(text.count("when: domain_name == 'NORTH'"), 8)
        playbooks = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(len(playbooks["NORTH"]), 21)
        self.assertEqual(
            playbooks["NORTH"],
            [play for play in playbooks["GOAD"] if play != "ad-trusts.yml"],
        )
        self.assertNotIn("north-phase05-06-laps-gmsa.yml", playbooks["NORTH"])
        self.assertNotIn("north-phase05-06-laps-gmsa.yml", playbooks["GOAD"])

    def test_phase01_orders_schema_before_directory_before_workstation(self):
        plays = yaml.safe_load(PHASE01.read_text(encoding="utf-8"))
        fixture_plays = {}
        for play in plays:
            role_tasks = []
            for task in play.get("tasks", []):
                if "ansible.builtin.include_role" in task:
                    include = task["ansible.builtin.include_role"]
                    if include.get("name") == "phase05_06/laps_gmsa":
                        role_tasks.append(task)
            if role_tasks:
                phase = role_tasks[0]["vars"]["north_laps_gmsa_phase"]
                fixture_plays[phase] = play
        self.assertEqual(list(fixture_plays), ["schema", "directory", "workstation"])
        self.assertEqual(fixture_plays["schema"]["hosts"], "ws01")
        self.assertEqual(fixture_plays["directory"]["hosts"], "dc02")
        self.assertEqual(fixture_plays["workstation"]["hosts"], "ws01")
        for phase, play in fixture_plays.items():
            self.assertTrue(
                any("ansible.builtin.include_vars" in task for task in play["tasks"]),
                f"{phase} play must reload canonical NORTH data",
            )

    def test_role_uses_forest_credential_for_schema_kds_and_north_admin_for_fixture(self):
        schema_tasks = SCHEMA_TASKS.read_text(encoding="utf-8")
        directory_tasks = DIRECTORY_TASKS.read_text(encoding="utf-8")
        workstation_tasks = WORKSTATION_TASKS.read_text(encoding="utf-8")
        self.assertIn("ForestCredential", schema_tasks)
        self.assertIn("username: \"{{ admin_user }}@sevenkingdoms.local\"", schema_tasks)
        self.assertIn("lab.domains['sevenkingdoms.local'].domain_password", schema_tasks)
        self.assertIn("become_user: \"{{ admin_user }}@north.sevenkingdoms.local\"", schema_tasks)
        self.assertIn("dc02-kds.ps1", directory_tasks)
        self.assertIn("dc02-directory.ps1", directory_tasks)
        self.assertIn("become_user: \"{{ admin_user }}@sevenkingdoms.local\"", directory_tasks)
        self.assertIn("become_user: \"{{ admin_user }}@north.sevenkingdoms.local\"", directory_tasks)
        self.assertIn("ReaderCredential", workstation_tasks)
        self.assertIn("username: \"NORTH\\\\samwell.tarly\"", workstation_tasks)
        self.assertIn("lab.domains['north.sevenkingdoms.local'].users['samwell.tarly'].password", workstation_tasks)
        for tasks in (schema_tasks, directory_tasks, workstation_tasks):
            self.assertIn("no_log: true", tasks)
            self.assertIn("error_action: stop", tasks)
        self.assertIn("domain_name == 'NORTH'", ONDEMAND.read_text(encoding="utf-8"))

    def test_schema_script_uses_native_cmdlet_only_when_missing_and_retains_on_remove(self):
        text = SCHEMA_SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "ValidateSet('apply', 'validate', 'remove')",
            "msLAPS-Password",
            "msLAPS-PasswordExpirationTime",
            "msLAPS-EncryptedPassword",
            "msLAPS-EncryptedPasswordHistory",
            "msLAPS-EncryptedDSRMPassword",
            "msLAPS-EncryptedDSRMPasswordHistory",
            "CN=ms-LAPS-Encrypted-Password-Attributes,CN=Extended-Rights",
            "f3531ec6-6330-4f8e-8d39-7a671fbac605",
            "validAccesses",
            "Update-LAPSADSchema -Credential $ForestCredential -Confirm:$false",
            "kingslanding.sevenkingdoms.local",
            "GOAD_LAB_PROFILE=NORTH ./scripts/lab-mode.sh provisioning",
            "$Ansible.CheckMode",
            "$Ansible.Changed",
            "SCHEMA=RETAINED",
            "Get-LapsSchemaState -ExtendedRightServer $schemaMaster",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("Set-LapsADComputerSelfPermission", text)
        self.assertNotIn("New-ADObject", text)
        self.assertNotIn("Remove-ADObject", text)
        remove_branch = text.index("if ($Action -eq 'remove')")
        update = text.index("Update-LAPSADSchema")
        self.assertLess(remove_branch, update)

    def test_kds_script_creates_one_backdated_root_key_and_retains_it(self):
        text = KDS_SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "CN=Master Root Keys,CN=Group Key Distribution Service,CN=Services,CN=Configuration,DC=sevenkingdoms,DC=local",
            "Add-KdsRootKey -EffectiveTime (Get-Date).AddHours(-10) -Confirm:$false",
            "Get-ADObject -SearchBase $kdsContainer -SearchScope OneLevel",
            "KDS=RETAINED",
            "$Ansible.CheckMode",
            "$Ansible.Changed",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("Remove-KdsRootKey", text)
        self.assertIn("SCHEMA_REPLICATION=SYNCED", text)
        self.assertIn("repadmin.exe /replicate $dcFqdn $schemaMaster $nc", text)

    def test_directory_script_creates_owned_gmsa_and_exact_reader_only_membership(self):
        text = DIRECTORY_SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "$gmsaName = 'gmsa_archive'",
            "CN=gmsa_archive,CN=Managed Service Accounts,DC=north,DC=sevenkingdoms,DC=local",
            "$gmsaDnsHostName = 'gmsa_archive.north.sevenkingdoms.local'",
            "$gmsaSpn = 'HTTP/gmsa_archive.north.sevenkingdoms.local'",
            "Kingdoms NORTH Phase 05/06 gMSA credential-access fixture; reader=samwell.tarly",
            "New-ADServiceAccount -Name $gmsaName",
            "-Path $gmsaPath",
            "-PrincipalsAllowedToRetrieveManagedPassword @($reader.DistinguishedName)",
            "msDS-GroupMSAMembership",
            "RawSecurityDescriptor",
            "Test-GmsaAllowedReaderOnly",
            "Remove-ADServiceAccount",
            "refusing to remove it",
            "refusing to modify it",
            "$Ansible.CheckMode",
            "$Ansible.Changed",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_directory_script_has_exact_object_scoped_native_laps_grants(self):
        text = DIRECTORY_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("msLAPS-PasswordExpirationTime", text)
        self.assertIn("msLAPS-Password", text)
        self.assertIn("msLAPS-EncryptedPassword", text)
        self.assertIn("msLAPS-EncryptedPasswordHistory", text)
        self.assertIn("f3531ec6-6330-4f8e-8d39-7a671fbac605", text)
        self.assertIn("ActiveDirectoryAccessRule", text)
        self.assertIn("ActiveDirectorySecurityInheritance]::None", text)
        self.assertIn("[Guid]::Empty", text)
        self.assertIn("InheritedObjectType", text)
        # Native Windows LAPS grants 6 self + 7 reader permissions; AD coalesces
        # same-principal/object-rights into 3 + 4 stored ACEs.
        self.assertIn("Grants = 2", text)
        self.assertIn("Grants = 1", text)
        self.assertIn("Grants = 3", text)
        self.assertIn("LogicalGrantCount = 2", text)
        self.assertIn("ACL_SELF_GRANTS=", text)
        self.assertIn("ACL_READER_GRANTS=", text)
        self.assertIn("ACL_SELF_STORED_ACE_COUNT=", text)
        self.assertIn("ACL_READER_STORED_ACE_COUNT=", text)
        self.assertIn("Assert-NoUnexpectedLapsAces", text)
        self.assertIn("Get-ComputerLapsDataPresent", text)
        self.assertIn("Set-ADObject -Identity $computerDn -Clear $presentLapsData -Server $dcFqdn", text)
        self.assertIn("WS01_LAPS_VALUES=CLEARED", text)
        self.assertIn("WS01_LAPS_VALUES=SKIPPED_UNOWNED", text)
        self.assertIn("GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier])", text)
        self.assertIn("Set-ADObject -Identity $computerDn -Replace @{ nTSecurityDescriptor = $securityDescriptor }", text)
        self.assertIn("RemoveAccessRuleSpecific", text)
        self.assertIn("CN=WS01,CN=Computers,DC=north,DC=sevenkingdoms,DC=local", text)
        self.assertNotIn("Set-LapsADComputerSelfPermission", text)
        self.assertNotIn("Set-LapsADReadPasswordPermission", text)
        self.assertNotIn("Set-LapsADResetPasswordPermission", text)
        self.assertNotIn("-InheritanceType", text)
        self.assertIn("ACL=SKIPPED_SCHEMA_ABSENT", text)

    def test_directory_script_cleans_leftover_group_only_with_exact_guard(self):
        text = DIRECTORY_SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "$leftoverDn = 'CN=NKDemoSvcHosts,CN=Users,DC=north,DC=sevenkingdoms,DC=local'",
            "$leftoverDescription = 'NORTH disabled example: intentionally empty authorization group'",
            "[int]$Group.groupType -eq -2147483646",
            "memberCount -eq 0",
            "memberOfCount -eq 0",
            "managedByEmpty",
            "Test-LeftoverSvcHostsOwned",
            "SKIPPED_UNEXPECTED",
            "Remove-ADGroup -Identity $leftoverDn -Server $dcFqdn -Confirm:$false",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("Remove-ADGroup -Identity $leftoverDn -Server $dcFqdn -Confirm:$false -ErrorAction SilentlyContinue", text)

    def test_workstation_script_configures_laps_policy_dedicated_admin_and_reader_proof(self):
        text = WORKSTATION_SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "$accountName = 'lapsadmin'",
            "Kingdoms NORTH Phase05/06 lapsadmin fixture",
            "Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\LAPS",
            "BackupDirectory = @{ Kind = 'DWord'; Value = 2 }",
            "AdministratorAccountName = @{ Kind = 'String'; Value = $accountName }",
            "PasswordAgeDays = @{ Kind = 'DWord'; Value = 30 }",
            "PasswordLength = @{ Kind = 'DWord'; Value = 20 }",
            "PasswordComplexity = @{ Kind = 'DWord'; Value = 4 }",
            "ADPasswordEncryptionEnabled = @{ Kind = 'DWord'; Value = 1 }",
            "ADPasswordEncryptionPrincipal = @{ Kind = 'String'; Value = 'NORTH\\samwell.tarly' }",
            "S-1-5-32-544",
            "Get-LAPSADPassword -Identity $computerName",
            "-DecryptionCredential $ReaderCredential",
            "-DomainController $dcFqdn -AsPlainText",
            "EncryptedPassword",
            "DecryptionStatus",
            "Invoke-LapsPolicyProcessing",
            "Get-LapsAdminAccount",
            "Remove-LocalUser",
            "refusing to modify it",
            "refusing to remove it",
            "$Ansible.CheckMode",
            "$Ansible.Changed",
            "WORKSTATION=WOULD_APPLY",
            "WORKSTATION=REMOVED",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("New-LocalUser -Name 'Administrator'", text)
        self.assertNotIn("AdministratorAccountName = @{ Kind = 'String'; Value = 'Administrator' }", text)
        self.assertNotIn("Guacamole", text)
        self.assertNotIn("Set-LapsAD", text)

    def test_on_demand_playbook_requires_confirmation_and_supports_all_phases(self):
        raw = ONDEMAND.read_text(encoding="utf-8")
        plays = yaml.safe_load(raw)
        self.assertEqual(len(plays), 3)
        self.assertEqual([play["hosts"] for play in plays], ["ws01", "dc02", "ws01"])
        for play in plays:
            self.assertEqual(play["vars"]["north_laps_gmsa_action"], "validate")
            self.assertFalse(play["vars"]["north_laps_gmsa_confirm"])
        self.assertIn("domain_name == 'NORTH'", raw)
        self.assertIn("north_laps_gmsa_action in ['validate', 'apply', 'remove']", raw)
        self.assertIn("north_laps_gmsa_action == 'validate' or (north_laps_gmsa_confirm | bool)", raw)
        self.assertIn("ad/NORTH/data/config.json", raw)
        phases = []
        for play in plays:
            include = [task["ansible.builtin.include_role"] for task in play["tasks"]
                       if "ansible.builtin.include_role" in task][0]
            self.assertEqual(include["name"], "phase05_06/laps_gmsa")
            phase = [task for task in play["tasks"] if "ansible.builtin.include_role" in task][0]["vars"]["north_laps_gmsa_phase"]
            phases.append(phase)
        self.assertEqual(phases, ["schema", "directory", "workstation"])

    def test_role_validates_action_phase_and_passes_only_action(self):
        defaults = DEFAULTS.read_text(encoding="utf-8")
        tasks = TASKS.read_text(encoding="utf-8")
        self.assertIn("north_laps_gmsa_action: validate", defaults)
        self.assertIn("north_laps_gmsa_phase: directory", defaults)
        self.assertIn("north_laps_gmsa_action in ['apply', 'validate', 'remove']", tasks)
        self.assertIn("north_laps_gmsa_phase in ['schema', 'directory', 'workstation']", tasks)
        for phase in ("schema", "directory", "workstation"):
            self.assertIn(f"include_tasks: {phase}.yml", tasks)
        for task_file in (SCHEMA_TASKS, DIRECTORY_TASKS, WORKSTATION_TASKS):
            text = task_file.read_text(encoding="utf-8")
            self.assertIn('Action: "{{ north_laps_gmsa_action }}"', text)
            self.assertIn("inventory_hostname ==", text)

    def test_existing_north_config_and_upstream_roles_are_untouched(self):
        config = CONFIG.read_text(encoding="utf-8")
        self.assertIn('"samwell.tarly"', config)
        self.assertNotIn("gmsa_archive", config)
        self.assertIn('"laps_path": "OU=Laps,DC=north,DC=sevenkingdoms,DC=local"', config)
        # The upstream GOAD gMSA/LAPS roles are not repurposed for this fixture.
        upstream_gmsa = (ROOT / "ansible/roles/gmsa/tasks/main.yml").read_text(encoding="utf-8")
        self.assertNotIn("gmsa_archive", upstream_gmsa)
        for path in (ROOT / "ansible/roles/laps/dc/library/win_ad_dacl.ps1",
                     ROOT / "ansible/roles/settings/adjust_rights/tasks/main.yml"):
            self.assertTrue(path.is_file())

    def test_documentation_records_scope_markers_phases_and_evidence_boundary(self):
        text = DOC.read_text(encoding="utf-8")
        for fragment in (
            "north.sevenkingdoms.local",
            "gmsa_archive",
            "samwell.tarly",
            "lapsadmin",
            "f3531ec6-6330-4f8e-8d39-7a671fbac605",
            "6 self",
            "7 reader",
            "3 stored",
            "4 stored",
            "NKDemoSvcHosts",
            "GOAD_LAB_PROFILE=NORTH ./scripts/lab-mode.sh provisioning",
            "north-phase05-06-laps-gmsa.yml",
            "NORTH_PHASE05_06_LAPS_GMSA_DIRECTORY=PASS",
            "NORTH_PHASE05_06_LAPS_GMSA_WORKSTATION=PASS",
            "retained",
            "Evidence boundary",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
