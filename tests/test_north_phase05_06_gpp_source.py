"""NORTH Phase 05/06 GPP fixture source contract; offline only."""
import base64
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "ansible/roles/phase05_06/gpp"
SCRIPT = ROLE / "files/gpp-fixture.ps1"
TASKS = ROLE / "tasks/main.yml"
DEFAULTS = ROLE / "defaults/main.yml"
PHASE01 = ROOT / "ansible/phase01.yml"
ONDEMAND = ROOT / "ansible/north-phase05-06-gpp.yml"
MANIFEST = ROOT / "playbooks.yml"
DOC = ROOT / "docs/north-phase05-06-gpp-fixture.md"
CPASSWORD = "K7QxMZTcQCb6tcaUt149GOpteC5vdk1m9fclrVml/zA="


class NorthPhase0506GppSourceTests(unittest.TestCase):
    def test_fixture_role_and_documentation_exist(self):
        for path in (SCRIPT, TASKS, DEFAULTS, ONDEMAND, DOC):
            with self.subTest(path=path):
                self.assertTrue(path.is_file(), path)

    def test_fresh_install_uses_existing_phase01_playbook_with_north_only_guard(self):
        text = PHASE01.read_text(encoding="utf-8")
        self.assertIn("name: phase05_06/gpp", text)
        self.assertIn("north_gpp_action: apply", text)
        self.assertIn("when: domain_name == 'NORTH'", text)
        self.assertIn("domain_name in ['GOAD', 'NORTH']", text)
        self.assertIn('file: "../ad/{{ domain_name }}/data/config.json"', text)
        # Keep the immutable 21-play NORTH install manifest unchanged.
        playbooks = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(len(playbooks["NORTH"]), 21)
        self.assertEqual(
            playbooks["NORTH"],
            [play for play in playbooks["GOAD"] if play != "ad-trusts.yml"],
        )
        self.assertNotIn("north-phase05-06-gpp.yml", playbooks["NORTH"])
        self.assertNotIn("north-phase05-06-gpp.yml", playbooks["GOAD"])

    def test_script_requires_winterfell_and_pins_north_domain_and_server(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for fragment in (
            "$domain = 'north.sevenkingdoms.local'",
            "$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'",
            "$dcFqdn = 'winterfell.north.sevenkingdoms.local'",
            "$system.Name -ine 'WINTERFELL'",
            "$system.Domain -ine $domain",
            "$system.DomainRole -lt 4",
            "Get-GPO -Name $gpoName -Domain $domain -Server $dcFqdn",
            "New-GPO -Name $gpoName -Domain $domain -Server $dcFqdn",
            "Remove-GPO -Name $gpoName -Domain $domain -Server $dcFqdn",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_apply_is_idempotent_and_never_deletes_or_links_policies(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("ValidateSet('apply', 'validate', 'remove')", text)
        remove_branch = text.index("if ($Action -eq 'remove')")
        remove_gpo = text.index("Remove-GPO -Name $gpoName")
        self.assertLess(remove_branch, remove_gpo)
        for forbidden in ("New-GPLink", "Set-GPLink", "Remove-GPLink", "New-LocalUser", "net user"):
            self.assertNotIn(forbidden, text)
        self.assertIn("Get-GppGpoLinks", text)
        self.assertIn("gPLink", text)
        self.assertIn("-SearchScope Subtree", text)
        self.assertIn("does not carry the Kingdoms NORTH fixture ownership comment", text)
        # Get-GPO exposes the GPO comment through Microsoft.GroupPolicy.Gpo.Description.
        self.assertIn("[string]$gpo.Description -cne $gpoComment", text)
        self.assertNotIn("$gpo.Comment", text)
        self.assertIn("refusing to modify or remove it", text)
        self.assertIn("WOULD_REMOVE", text)
        self.assertIn("$Ansible.CheckMode", text)
        self.assertIn("$Ansible.Changed", text)

    def test_groups_xml_is_complete_and_uses_known_answer_cpassword(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(f"$expectedCpassword = '{CPASSWORD}'", text)
        self.assertEqual(len(base64.b64decode(CPASSWORD)), 32)
        for attribute in (
            'action="C"',
            'newName=""',
            'fullName=""',
            'description=""',
            'cpassword="__CPASSWORD__"',
            'changeLogon="0"',
            'noChange="0"',
            'neverExpires="0"',
            'acctDisabled="0"',
            'userName="__ACCOUNT__"',
        ):
            with self.subTest(attribute=attribute):
                self.assertIn(attribute, text)
        self.assertIn("Replace('__CPASSWORD__', $expectedCpassword)", text)
        self.assertIn("Replace('__ACCOUNT__', $accountName)", text)
        self.assertIn("$accountName = 'vulnerable_admin'", text)
        self.assertIn("$expectedPlaintext = 'Heartsbane2026'", text)
        self.assertIn("ConvertFrom-GppCpassword", text)
        self.assertIn("GetAttribute('cpassword')", text)
        self.assertNotIn("New-GPLink", text)

        match = re.search(r"\$desiredXml = @'\r?\n(.*?)\r?\n'@\.Replace", text, re.S)
        self.assertIsNotNone(match)
        rendered = match.group(1).replace('__CPASSWORD__', CPASSWORD).replace('__ACCOUNT__', 'vulnerable_admin')
        root = ET.fromstring(rendered)
        self.assertEqual(root.tag, 'Groups')
        user = root.find('User')
        self.assertIsNotNone(user)
        properties = user.find('Properties')
        self.assertIsNotNone(properties)
        self.assertEqual(properties.attrib['cpassword'], CPASSWORD)
        self.assertEqual(properties.attrib['userName'], 'vulnerable_admin')

    def test_role_pins_north_domain_admin_and_passes_only_the_action(self):
        tasks = TASKS.read_text(encoding="utf-8")
        defaults = DEFAULTS.read_text(encoding="utf-8")
        self.assertIn("north_gpp_action: validate", defaults)
        self.assertIn("lookup('file', role_path + '/files/gpp-fixture.ps1')", tasks)
        self.assertIn("Action: \"{{ north_gpp_action }}\"", tasks)
        self.assertIn("become_user: \"{{ admin_user }}@north.sevenkingdoms.local\"", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertIn("north_gpp_action in ['apply', 'validate', 'remove']", tasks)

    def test_on_demand_playbook_requires_confirmation_for_changes(self):
        raw = ONDEMAND.read_text(encoding="utf-8")
        play = yaml.safe_load(raw)
        self.assertEqual(len(play), 1)
        self.assertEqual(play[0]["hosts"], "dc02")
        self.assertEqual(play[0]["vars"]["north_gpp_action"], "validate")
        self.assertFalse(play[0]["vars"]["north_gpp_confirm"])
        self.assertIn("domain_name == 'NORTH'", raw)
        self.assertIn("north_gpp_action == 'validate' or (north_gpp_confirm | bool)", raw)
        self.assertIn("name: phase05_06/gpp", raw)
        self.assertIn("ad/NORTH/data/config.json", raw)
        include_role = [task["ansible.builtin.include_role"] for task in play[0]["tasks"]
                        if "ansible.builtin.include_role" in task][0]
        self.assertEqual(include_role, {"name": "phase05_06/gpp"})

    def test_documentation_records_scope_markers_and_manual_paths(self):
        text = DOC.read_text(encoding="utf-8")
        for fragment in (
            "north.sevenkingdoms.local",
            "Kingdoms - Phase 05-06 - Legacy Admin Policy",
            "unlinked",
            "No local account",
            CPASSWORD,
            "Heartsbane2026",
            "NORTH_PHASE05_06_GPP=PASS",
            "north-phase05-06-gpp.yml",
            "gpp_password",
            "spider_plus",
            "rickon.stark",
            "Module 05",
            "Module 06",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
