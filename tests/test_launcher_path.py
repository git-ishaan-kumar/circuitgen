"""PATH diagnostics must describe the running installation, not a different one."""
import io
import os
import shutil
import sys
import tempfile
import unittest
from importlib.metadata import PathDistribution
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from circuitgen import doctor, syspath


class LauncherTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        environment = patch.dict(os.environ, {"PATH": ""}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def file(self, *parts):
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return path

    def test_an_unrelated_launcher_on_path_is_not_the_installed_launcher(self):
        other = self.file("other", "circuit")
        with patch("shutil.which", return_value=str(other)):
            self.assertIsNone(syspath.find_installed_launcher([self.root]))

    def test_uses_recorded_launcher_even_when_another_scripts_dir_exists(self):
        # A user installation's scripts need not live under the current interpreter prefix.
        name = "circuit.exe" if sys.platform == "win32" else "circuit"
        launcher = self.file("user bin", name)
        wrong = self.file("system bin", name)
        record = self.file("site", "circuitgen.dist-info", "RECORD")
        record.write_text(f"../user bin/{name},,\n", encoding="utf-8")
        dist = PathDistribution(record.parent)
        with patch("importlib.metadata.distribution", return_value=dist), \
             patch("sysconfig.get_path", return_value=str(wrong.parent)), \
             patch("shutil.which", return_value=str(wrong)):
            self.assertEqual(syspath.find_installed_launcher(), launcher)
            launcher.unlink()
            self.assertIsNone(syspath.find_installed_launcher())
            record.write_text("circuitgen/__init__.py,,\n", encoding="utf-8")
            self.assertIsNone(syspath.find_installed_launcher())

    def test_hard_link_exposed_by_tool_manager_is_not_a_conflict(self):
        name = "circuit.exe" if sys.platform == "win32" else "circuit"
        launcher = self.file("tools", name)
        exposed = self.root / name
        os.link(launcher, exposed)
        with patch.object(doctor, "find_installed_launcher", return_value=launcher), \
             patch.dict(os.environ, PATH=os.pathsep.join(map(str, (exposed.parent, launcher.parent)))), \
             patch("shutil.which", return_value=str(exposed)):
            _, checks = doctor.check_launcher_and_path()
        self.assertEqual([check.status for check in checks], ["PASS"])

    def test_copied_windows_pipx_launcher_is_not_a_conflict(self):
        prefix = self.root / "pipx env"
        self.file(prefix, "pipx_metadata.json")
        launcher = self.file(prefix, "Scripts", "circuit.exe")
        launcher.write_bytes(b"launcher bound to interpreter A")
        exposed = self.file("bin", "circuit.exe")
        shutil.copy2(launcher, exposed)
        with patch.object(sys, "platform", "win32"), patch.object(sys, "prefix", str(prefix)), \
             patch.object(doctor, "find_installed_launcher", return_value=launcher), \
             patch.dict(os.environ, PATH=os.pathsep.join(map(str, (exposed.parent, launcher.parent)))), \
             patch("shutil.which", return_value=str(exposed)):
            _, checks = doctor.check_launcher_and_path()
            self.assertEqual([c.status for c in checks], ["PASS"])
            # Same size and timestamps are not evidence of the same target interpreter.
            exposed.write_bytes(b"launcher bound to interpreter B")
            shutil.copystat(launcher, exposed)
            _, checks = doctor.check_launcher_and_path()
            self.assertEqual([c.status for c in checks], ["WARNING", "WARNING"])

    def test_missing_exposed_tool_launcher_needs_more_than_shell_setup(self):
        for marker, bin_var, repair in (
            ("pipx_metadata.json", "PIPX_BIN_DIR", "pipx reinstall circuitgen"),
            ("uv-receipt.toml", "UV_TOOL_BIN_DIR", "uv tool install --reinstall circuitgen"),
        ):
            with self.subTest(marker=marker):
                prefix = self.root / marker.split(".")[0]
                self.file(prefix, marker)
                launcher = self.file(prefix, "bin", "circuit")
                exposed_dir = self.root / "tool bin"
                exposed_dir.mkdir(exist_ok=True)
                with patch.object(sys, "prefix", str(prefix)), \
                     patch.dict(os.environ, {"PATH": str(exposed_dir), bin_var: str(exposed_dir)}), \
                     patch.object(doctor, "find_installed_launcher", return_value=launcher), \
                     patch("shutil.which", return_value=None):
                    _, checks = doctor.check_launcher_and_path()
                self.assertEqual(checks[0].status, "FAIL")
                self.assertIn(repair, checks[0].recommendation)
                # A missing internal script likewise needs its manager, not pip or shell setup.
                with patch.object(sys, "prefix", str(prefix)), \
                     patch.object(doctor, "find_installed_launcher", return_value=None):
                    internal, _ = doctor.check_launcher_and_path()
                self.assertEqual(internal.status, "FAIL")
                self.assertIn(repair, internal.recommendation)

    def test_managed_standalone_layouts_name_the_package_launcher(self):
        for system, path, expected in (
            ("darwin", "/brew/Caskroom/circuitgen/1.4.1/archive/circuit", "brew shellenv"),
            ("linux", "/usr/lib/circuitgen/circuit", "/usr/bin/circuit"),
        ):
            with self.subTest(system=system), patch.object(sys, "platform", system), \
                 patch.object(sys, "frozen", True, create=True), \
                 patch.object(doctor, "find_installed_launcher", return_value=Path(path)), \
                 patch("shutil.which", return_value=None):
                _, checks = doctor.check_launcher_and_path()
                self.assertIn(expected, checks[0].recommendation)

    def test_portable_launcher_wins_over_another_installation(self):
        for system, name in (("darwin", "circuit"), ("linux", "circuit"), ("win32", "circuit.exe")):
            with self.subTest(system=system):
                bundled = self.file("portable folder", name)
                other = self.file("unrelated scripts", name)
                with patch.object(sys, "platform", system), \
                     patch.object(sys, "frozen", True, create=True), \
                     patch.object(sys, "executable", str(bundled)), \
                     patch("sysconfig.get_path", return_value=str(other.parent)), \
                     patch("shutil.which", return_value=str(other)):
                    found, checks = doctor.check_launcher_and_path()
                self.assertIn(str(bundled), found.message)
                self.assertEqual(checks[0].status, "WARNING")
                self.assertIn(str(other), checks[0].message)

    def test_frozen_executable_with_a_different_name_does_not_supply_circuit(self):
        renamed = self.file("bundle", "renamed")
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(renamed)):
            self.assertIsNone(syspath.find_installed_launcher())

    def test_portable_missing_from_path_has_portable_instructions(self):
        for system, name in (("darwin", "circuit"), ("linux", "circuit"), ("win32", "circuit.exe")):
            with self.subTest(system=system):
                bundled = self.file("portable folder", name)
                with patch.object(sys, "platform", system), \
                     patch.object(sys, "frozen", True, create=True), \
                     patch.object(doctor, "find_installed_launcher", return_value=bundled), \
                     patch("shutil.which", return_value=None):
                    _, checks = doctor.check_launcher_and_path()
                advice = checks[0].recommendation
                self.assertIn(str(bundled.parent), advice)
                self.assertIn("mov", advice.lower())
                self.assertNotIn("pipx", advice)
                if system == "win32":
                    self.assertIn(r".\circuit.exe setup-path --check", advice)
                    self.assertNotIn("python -m", advice)

    def test_python_install_guidance_uses_manager_metadata(self):
        for marker, expected in ((None, "scripts"), ("pipx_metadata.json", "pipx ensurepath"),
                                 ("uv-receipt.toml", "uv tool update-shell")):
            with self.subTest(marker=marker):
                prefix = self.root / (marker or "pip")
                launcher = self.file(prefix, "scripts", "circuit")
                if marker:
                    self.file(prefix, marker)
                with patch.object(sys, "prefix", str(prefix)), \
                     patch.object(sys, "base_prefix", str(prefix)), \
                     patch.object(sys, "platform", "linux"), \
                     patch.object(doctor, "find_installed_launcher", return_value=launcher), \
                     patch("shutil.which", return_value=None):
                    _, checks = doctor.check_launcher_and_path()
                self.assertIn(expected, checks[0].recommendation)
                if marker is None:
                    self.assertIn(str(launcher.parent), checks[0].recommendation)
                    self.assertNotIn("pipx", checks[0].recommendation)

    def test_windows_portable_setup_check_selects_bundle_without_writing(self):
        bundled = self.file("portable", "circuit.exe")
        wrong = self.file("other", "circuit.exe")
        out = io.StringIO()
        with patch.object(sys, "platform", "win32"), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(bundled)), \
             patch("sysconfig.get_path", return_value=str(wrong.parent)), \
             patch("shutil.which", return_value=None), \
             patch.dict(sys.modules, winreg=SimpleNamespace(REG_SZ=1, REG_EXPAND_SZ=2)), \
             patch.object(syspath, "get_persistent_windows_user_path", return_value=("", 2)), \
             patch.object(syspath, "write_persistent_windows_user_path") as write, \
             patch.object(syspath, "broadcast_environment_change") as broadcast:
            self.assertEqual(syspath.setup_windows_path(check_only=True, stdout=out), 1)
        self.assertIn("[NEEDS SETUP]", out.getvalue())
        self.assertIn(str(bundled.parent), out.getvalue())
        self.assertNotIn(str(wrong.parent), out.getvalue())
        self.assertIn(r".\circuit.exe setup-path", out.getvalue())
        self.assertIn("mov", out.getvalue().lower())
        write.assert_not_called()
        broadcast.assert_not_called()

    def test_shadowed_windows_launcher_reports_conflict_before_path_setup(self):
        bundled = self.file("portable", "circuit.exe")
        wrong = self.file("other", "circuit.exe")
        bundled.chmod(0o755)
        wrong.chmod(0o755)
        path = os.pathsep.join(map(str, (wrong.parent, bundled.parent)))
        with patch.object(syspath, "is_wsl", return_value=False), \
             patch.object(syspath, "is_windows", return_value=True), \
             patch.object(syspath, "find_installed_launcher", return_value=bundled), \
             patch.dict(os.environ, PATH=path, PATHEXT=".EXE"), \
             patch.dict(sys.modules, winreg=SimpleNamespace(REG_SZ=1, REG_EXPAND_SZ=2)), \
             patch("builtins.input") as prompt, \
             patch.object(syspath, "write_persistent_windows_user_path") as write, \
             patch.object(syspath, "broadcast_environment_change") as broadcast:
            for user_path in (str(bundled.parent), ""):
                for options in ({"check_only": True}, {"yes": True}, {}):
                    with self.subTest(user_path=user_path, options=options), patch.object(
                        syspath, "get_persistent_windows_user_path", return_value=(user_path, 2)
                    ):
                        out = io.StringIO()
                        self.assertEqual(syspath.setup_windows_path(stdout=out, **options), 1)
                        self.assertIn(f"[CONFLICT] 'circuit' resolves to {wrong}, not {bundled}", out.getvalue())
                        self.assertNotIn("[NEEDS SETUP]", out.getvalue())
                        write.assert_not_called()
                        broadcast.assert_not_called()
                        prompt.assert_not_called()

    def test_windows_portable_apply_appends_bundle_to_user_path_once(self):
        bundled = self.file("portable folder", "circuit.exe")
        previous = "%LOCALAPPDATA%\\Programs;"
        out = io.StringIO()
        with patch.object(sys, "platform", "win32"), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(bundled)), \
             patch.dict(sys.modules, winreg=SimpleNamespace(REG_SZ=1, REG_EXPAND_SZ=2)), \
             patch.object(syspath, "get_persistent_windows_user_path", return_value=(previous, 2)), \
             patch.object(syspath, "write_persistent_windows_user_path") as write, \
             patch.object(syspath, "broadcast_environment_change") as broadcast:
            code = syspath.setup_windows_path(yes=True, stdout=out)
        self.assertEqual(code, 0)
        write.assert_called_once_with(previous + str(bundled.parent), 2)
        broadcast.assert_called_once_with()
