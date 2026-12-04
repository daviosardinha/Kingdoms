"""NORTH Topic 18 reviewed MSI source-only regression checks.

These checks do not build, install or execute an MSI and never contact WS01.
"""
from pathlib import Path
import ast
import importlib.util
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WXS = ROOT / "ansible/roles/windows_lpe/files/always_install_elevated/KingdomProof.wxs"
BUILDER = ROOT / "scripts/build-north-topic18-msi.py"
PLAY = ROOT / "ansible/north-topic18-msi-proof.yml"
RUNNER = ROOT / "scripts/prepare-north-topic18.sh"
SHELL = ROOT / "ansible/roles/settings/north_kingdom_shell/files/KingdomShell.cs"
STAGE = ROOT / "ansible/north-kingdom-shell-pilot.yml"
POLICY = ROOT / "ansible/roles/windows_lpe/tasks/techniques/always_install_elevated.yml"


class NorthTopic18Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wxs = WXS.read_text()
        cls.play = PLAY.read_text()
        cls.runner = RUNNER.read_text()
        cls.launcher = SHELL.read_text()
        cls.stage = STAGE.read_text()
        cls.policy = POLICY.read_text()
        cls.builder = BUILDER.read_text()
        cls.root = ET.fromstring(cls.wxs)
        spec = importlib.util.spec_from_file_location("kingdom_topic18_msi", BUILDER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.build_module = module

    def test_scoped_product_and_deferred_system_custom_action(self):
        ns = {"w": "http://schemas.microsoft.com/wix/2006/wi"}
        product = self.root.find("w:Product", ns)
        self.assertIsNotNone(product)
        self.assertEqual(product.attrib["Id"], self.build_module.PRODUCT_CODE)
        package = product.find("w:Package", ns)
        self.assertEqual(package.attrib["InstallScope"], "perMachine")
        file = product.find("w:DirectoryRef/w:Component/w:File", ns)
        self.assertIsNotNone(file)
        self.assertEqual(file.attrib["Id"], "KingdomMsiPayloadFile")
        self.assertIn("KingdomMsiPayload", file.attrib["Source"])
        custom = product.find("w:CustomAction", ns)
        self.assertEqual(custom.attrib, {
            "Id": "LaunchKingdomMsiProof",
            "FileKey": "KingdomMsiPayloadFile",
            "ExeCommand": "--kingdoms-msi-proof",
            "Execute": "deferred",
            "Impersonate": "no",
            "Return": "check",
        })
        action = product.find("w:InstallExecuteSequence/w:Custom", ns)
        self.assertEqual(action.attrib["Action"], "LaunchKingdomMsiProof")
        self.assertEqual(action.attrib["After"], "InstallFiles")
        self.assertIn("NOT Installed", (action.text or ""))
        self.assertIn("NOT REMOVE", (action.text or ""))
        self.assertNotIn("powershell.exe", self.wxs)
        self.assertNotIn("https:", self.wxs)

    def test_msi_schema_verifier_requires_type_3090(self):
        m = self.build_module
        self.assertEqual(m.EXPECTED_TYPE, 3090)
        ast.parse(self.builder)
        tables = {
            "CustomAction": [
                ["LaunchKingdomMsiProof", "3090", "KingdomMsiPayloadFile", "--kingdoms-msi-proof"]
            ],
            "File": [["KingdomMsiPayloadFile", "NorthProofRegistry", "KingdomShell.exe", "0"]],
            "Property": [
                ["ALLUSERS", "1"],
                ["ProductCode", m.PRODUCT_CODE]
            ],
            "InstallExecuteSequence": [
                ["LaunchKingdomMsiProof", "NOT Installed AND NOT REMOVE", "5101"]
            ],
            "FeatureComponents": [["NorthProofFeature", "NorthProofRegistry"]],
            "Registry": [["NorthProofRegistry", "2", "Software\\Kingdoms\\NorthMsiProof", "Installed"]],
        }
        with patch.object(m, "records", side_effect=lambda path, table: tables[table]):
            with patch.object(m.Path, "is_file", return_value=True), \
                 patch.object(m.Path, "stat") as stat:
                stat.return_value.st_size = 10000
                self.assertEqual(m.verify("/fake/KingdomProof.msi")["custom_action_type"], 3090)
                tables["CustomAction"][0][1] = "1042"
                with self.assertRaises(RuntimeError):
                    m.verify("/fake/KingdomProof.msi")

    def test_msiinfo_export_parser_keeps_first_data_row(self):
        m = self.build_module
        raw = ("Action\tType\tSource\tTarget\r\n"
               "s72\ti2\tS72\tS255\r\n"
               "CustomAction\tAction\r\n"
               "LaunchKingdomMsiProof\t3090\tKingdomMsiPayloadFile\t--kingdoms-msi-proof\r\n")
        with patch.object(m, "run", return_value=raw):
            self.assertEqual(m.records("/fake/KingdomProof.msi", "CustomAction"),
                             [["LaunchKingdomMsiProof", "3090",
                               "KingdomMsiPayloadFile", "--kingdoms-msi-proof"]])

    def test_launcher_is_restricted_to_north_system_and_exact_msi_argument(self):
        src = self.launcher
        for marker in (
            "public static void Main(string[] args)",
            'String.Equals(args[0], "--kingdoms-msi-proof", StringComparison.Ordinal)',
            "WindowsIdentity.GetCurrent().IsSystem",
            'Environment.MachineName, "WS01"',
            "RickonSession()", "RunFromTask()",
        ):
            self.assertIn(marker, src)
        self.assertNotIn("TcpListener", src)
        self.assertNotIn("HttpClient", src)
        self.assertIn("msi_mode = '--kingdoms-msi-proof'", self.stage)
        self.assertIn("schema_version = 2", self.stage)
        self.assertIn("source_sha256 = $sourceHash", self.stage)
        self.assertIn("binary_sha256 = $compiledHash", self.stage)

    def test_provision_is_opt_in_hash_checked_and_never_executes_msi(self):
        for marker in (
            "north_topic18_allow_proof",
            "north_topic18_action in ['stage', 'validate', 'cleanup']",
            "Build and verify scoped MSI on Kali (never execute)",
            "ansible.builtin.fetch",
            "build-north-topic18-msi.py",
            "NORTH_TOPIC18_MSI_STAGED=PASS",
            "NORTH_TOPIC18_UNINSTALL_CONFIRMED=PASS",
            "msi_sha256",
            "NORTH WS01",
            "north.sevenkingdoms.local",
        ):
            self.assertIn(marker, self.play)
        self.assertNotIn("Start-Process", self.play)
        self.assertNotIn("msiexec.exe /i", self.play)
        self.assertNotIn("Start-ScheduledTask", self.play)

    def test_cli_flags_are_normalized_before_ansible_actions(self):
        src = self.runner
        self.assertIn('ACTION="$1"', src)
        self.assertIn('MODE="${ACTION#--}"', src)
        self.assertIn('"$ACTION" != "--validate"', src)
        self.assertIn('"$ACTION" != "--cleanup"', src)
        self.assertIn('\\\"north_topic18_action\\\":\\\"$MODE\\\"', src)
        self.assertNotIn('\\\"north_topic18_action\\\":\\\"$ACTION\\\"', src)

    def test_policy_is_real_and_source_exposes_missing_msi_as_gate(self):
        self.assertIn("New-ItemProperty -LiteralPath $machinePath -Name AlwaysInstallElevated -Value 1", self.policy)
        self.assertIn("HKU\\", self.policy)
        self.assertIn("NORTH_TOPIC18_MSI_BUILD=CACHED_PASS", self.builder)
        self.assertIn("Cached MSI differs from reviewed source", self.builder)
        self.assertIn("NORTH_TOPIC18_EXISTING_VERIFIED_BUILD=PASS", self.play)
        self.assertIn("north-topic18-msi-proof.yml", self.runner)
        self.assertIn("test_north_topic18_msi_source.py", self.runner)
        self.assertIn("--check", self.runner)
        self.assertIn("--stage", self.runner)
        self.assertNotIn("msiexec.exe /i", self.runner)


if __name__ == "__main__":
    unittest.main()
