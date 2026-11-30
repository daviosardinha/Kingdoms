"""Console-boundary sudo authentication; no privileged or VMware actions."""
import ast
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "goad_nomad.py"


class Base:
    def do_start(self, arg=""):
        return self.lab_manager.get_current_instance_provider().start()

    def do_stop(self, arg=""):
        return self.lab_manager.get_current_instance_provider().stop()

    def do_start_vm(self, arg):
        return self.lab_manager.get_current_instance_provider().start_vm(arg)

    def do_stop_vm(self, arg):
        return self.lab_manager.get_current_instance_provider().stop_vm(arg)


def make_console(profile="NORTH", tty=True, segmented=True):
    tree = ast.parse(SOURCE.read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "GoadNomad")
    names = {"_prime_north_lifecycle_sudo", "do_start", "do_stop", "do_start_vm",
             "do_stop_vm", "do_mode", "do_validate"}
    cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = dict(BaseGoad=Base, subprocess=subprocess, Log=Mock(),
                     sys=SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: tty)),
                     READY="installed")
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(SOURCE), "exec"), namespace)
    obj = namespace["GoadNomad"]()
    provider = Mock()
    provider.lab_name = profile
    provider.is_goad_nomad_segmented.return_value = segmented
    obj.lab_manager = Mock()
    obj.lab_manager.get_current_instance_provider.return_value = provider
    obj._nomad_provider = Mock(return_value=provider)
    return obj, provider


def rc(value):
    return subprocess.CompletedProcess([], value)


class NorthLifecycleSudoTests(unittest.TestCase):
    def test_expired_ticket_prompts_before_provider_start_or_stop(self):
        for command in ("start", "stop"):
            with self.subTest(command=command):
                console, provider = make_console()
                actions = []
                def run(args, **kwargs):
                    actions.append(args)
                    return rc(1 if "-n" in args else 0)
                getattr(provider, command).side_effect = lambda: actions.append("provider") or True
                with patch("subprocess.run", side_effect=run):
                    self.assertTrue(getattr(console, "do_" + command)())
                self.assertEqual(actions, [["sudo", "-n", "-v"], ["sudo", "-v"], "provider"])

    def test_cached_ticket_never_prompts_even_without_tty(self):
        console, provider = make_console(tty=False)
        with patch("subprocess.run", return_value=rc(0)) as run:
            self.assertTrue(console.do_start())
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["sudo", "-n", "-v"])
        provider.start.assert_called_once()

    def test_uncached_noninteractive_fails_without_prompt_or_guest_action(self):
        console, provider = make_console(tty=False)
        with patch("subprocess.run", return_value=rc(1)) as run:
            self.assertFalse(console.do_stop())
        run.assert_called_once()
        provider.stop.assert_not_called()

    def test_rejected_password_never_reaches_provider(self):
        console, provider = make_console()
        with patch("subprocess.run", side_effect=[rc(1), rc(1)]):
            self.assertFalse(console.do_start())
        provider.start.assert_not_called()

    def test_sudo_execution_error_fails_closed(self):
        console, provider = make_console()
        with patch("subprocess.run", side_effect=OSError("sudo missing")):
            self.assertFalse(console.do_stop())
        provider.stop.assert_not_called()

    def test_other_profiles_and_nonsegmented_provider_unchanged(self):
        for profile, segmented in (("GOAD", True), ("PURPLE", False), ("WSLPE", False), ("NORTH", False)):
            console, provider = make_console(profile, segmented=segmented)
            with patch("subprocess.run") as run:
                self.assertTrue(console.do_start())
            run.assert_not_called()
            provider.start.assert_called_once()

    def test_single_guest_operations_prime_before_dispatch(self):
        for command in ("start_vm", "stop_vm"):
            console, provider = make_console()
            with patch("subprocess.run", side_effect=[rc(1), rc(0)]) as run:
                self.assertTrue(getattr(console, "do_" + command)("GOAD-WS01"))
            self.assertEqual(run.call_count, 2)
            getattr(provider, command).assert_called_once_with("GOAD-WS01")

    def test_mode_status_never_prompts_and_mutating_mode_requires_sudo(self):
        console, provider = make_console(tty=False)
        with patch("subprocess.run", return_value=rc(1)) as run:
            console.do_mode("status")
            run.assert_not_called()
            self.assertFalse(console.do_mode("exercise"))
        provider.set_runtime_mode.assert_not_called()

    def test_validate_authentication_failure_never_changes_status(self):
        console, provider = make_console(tty=False)
        with patch("subprocess.run", return_value=rc(1)):
            self.assertFalse(console.do_validate())
        provider.validate_runtime.assert_not_called()
        console.lab_manager.get_current_instance.assert_not_called()


if __name__ == "__main__":
    unittest.main()
