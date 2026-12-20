"""Hidden helper processes, tray setup callback and Store app query without a console window."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import autostart
import process_utils
import store_apps


class ProcessUtilsTests(unittest.TestCase):
    def test_non_windows_has_no_hidden_options(self):
        with patch.object(process_utils.sys, "platform", "linux"):
            self.assertEqual(process_utils.hidden_window_options(), {})
            self.assertEqual(process_utils.hidden_process_options()["stdout"], process_utils.subprocess.DEVNULL)

    @unittest.skipUnless(sys.platform == "win32", "Windows-Optionen")
    def test_windows_hidden_window_options(self):
        options = process_utils.hidden_window_options()
        self.assertEqual(options["creationflags"], process_utils.subprocess.CREATE_NO_WINDOW)
        self.assertEqual(options["startupinfo"].wShowWindow, 0)
        self.assertTrue(options["startupinfo"].dwFlags & process_utils.subprocess.STARTF_USESHOWWINDOW)
        self.assertNotIn("stdout", options)

    @unittest.skipUnless(sys.platform == "win32", "Windows-Optionen")
    def test_windows_hidden_process_options_use_nul(self):
        options = process_utils.hidden_process_options()
        for stream in ("stdin", "stdout", "stderr"):
            self.assertEqual(options[stream], process_utils.subprocess.DEVNULL)


class HiddenCallersTests(unittest.TestCase):
    def test_store_apps_query_is_hidden(self):
        store_apps._cache.update(time=0.0, apps=[])
        result = Mock(returncode=0, stdout="[]", stderr="")
        with patch("store_apps.subprocess.run", return_value=result) as run, patch(
            "store_apps.hidden_window_options", return_value={"creationflags": 77}
        ):
            store_apps.list_apps()
        self.assertEqual(run.call_args.kwargs["creationflags"], 77)
        self.assertTrue(run.call_args.kwargs["capture_output"])

    def test_autostart_powershell_is_hidden(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        startup = Path(temp.name)
        (startup / autostart.SHORTCUT_NAME).write_text("", encoding="utf-8")
        with patch("autostart.get_startup_dir", return_value=startup), patch(
            "autostart.subprocess.run"
        ) as run, patch("autostart.hidden_window_options", return_value={"creationflags": 88}):
            run.return_value.returncode = 0
            self.assertTrue(autostart.set_autostart(True))
        self.assertEqual(run.call_args.kwargs["creationflags"], 88)


class TraySetupTests(unittest.TestCase):
    def test_setup_shows_icon_and_starts_tooltip_thread(self):
        icon = Mock()
        icon.title = "WinCtrl"
        with patch("app.threading.Thread") as thread:
            app.tray_setup(icon)
        self.assertTrue(icon.visible)
        self.assertEqual(thread.call_args.kwargs["target"], app.tray_tooltip)


if __name__ == "__main__":
    unittest.main()
