"""Autostart starts WinCtrl with --autostart, so the browser does not open at Windows logon."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import autostart


class OpenBrowserTests(unittest.TestCase):
    def test_manual_start_opens_browser(self):
        self.assertTrue(app.open_browser_on_start(["WinCtrl.exe"]))
        self.assertTrue(app.open_browser_on_start(["python", "app.py"]))

    def test_autostart_does_not_open_browser(self):
        self.assertFalse(app.open_browser_on_start(["WinCtrl.exe", "--autostart"]))
        self.assertFalse(app.open_browser_on_start(["pythonw", r"C:\WinCtrl\app.py", "--autostart"]))


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.startup = self.base / "Startup"
        self.startup.mkdir()
        (self.startup / autostart.SHORTCUT_NAME).write_text("", encoding="utf-8")
        dir_patch = patch.object(autostart, "get_startup_dir", return_value=self.startup)
        self.run = patch.object(autostart.subprocess, "run").start()
        self.run.return_value.returncode = 0
        dir_patch.start()
        self.addCleanup(dir_patch.stop)
        self.addCleanup(patch.stopall)

    def created_command(self):
        self.assertTrue(self.run.called)
        args = self.run.call_args.args[0]
        self.assertEqual(args[:2], ["powershell", "-NoProfile"])
        return args[-1]

    def test_frozen_exe_uses_autostart_flag(self):
        exe = self.base / "WinCtrl.exe"
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(exe)):
            self.assertTrue(autostart.set_autostart(True))
        command = self.created_command()
        exe = exe.resolve()
        self.assertIn(f"$s.TargetPath = '{exe}';", command)
        self.assertIn("$s.Arguments = '--autostart';", command)

    def test_venv_shortcut_uses_autostart_flag(self):
        app_py = self.base / "app.py"
        app_py.write_text("", encoding="utf-8")
        pythonw = self.base / ".venv" / "Scripts" / "pythonw.exe"
        pythonw.parent.mkdir(parents=True)
        pythonw.write_text("", encoding="utf-8")
        with patch.object(autostart, "__file__", str(app_py)):
            self.assertTrue(autostart.set_autostart(True))
        command = self.created_command()
        pythonw = pythonw.resolve()
        app_py = app_py.resolve()
        self.assertIn(f"$s.TargetPath = '{pythonw}';", command)
        self.assertIn(f'''$s.Arguments = '"{app_py}" --autostart';''', command)

    def test_start_bat_shortcut_uses_autostart_flag(self):
        app_py = self.base / "app.py"
        app_py.write_text("", encoding="utf-8")
        start_bat = self.base / "start.bat"
        start_bat.write_text("", encoding="utf-8")
        with patch.object(autostart, "__file__", str(app_py)):
            self.assertTrue(autostart.set_autostart(True))
        command = self.created_command()
        start_bat = start_bat.resolve()
        self.assertIn(f"$s.TargetPath = '{start_bat}';", command)
        self.assertIn("$s.Arguments = '--autostart';", command)

    def test_start_bat_forwards_arguments(self):
        text = (ROOT / "start.bat").read_text(encoding="utf-8")
        self.assertIn("app.py %*", text)

    def test_installer_autostart_shortcut_uses_flag(self):
        text = (ROOT / "installer" / "WinCtrl.iss").read_text(encoding="utf-8")
        line = next(line for line in text.splitlines() if line.startswith('Name: "{userstartup}'))
        self.assertIn('Parameters: "--autostart"', line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
