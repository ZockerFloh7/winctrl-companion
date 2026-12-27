"""Notification helper tests; PowerShell and tkinter are mocked and never started."""
import base64
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import notifications


def decode_script(command):
    return base64.b64decode(command[-1]).decode("utf-16-le")


class ToastTests(unittest.TestCase):
    def test_toast_runs_powershell_with_escaped_xml(self):
        with patch("notifications.subprocess.run") as run, patch.object(sys, "platform", "linux"):
            notifications.toast("Aktion <ok> & 'fertig'", "Zeile 1\nZeile 2")
        args, kwargs = run.call_args
        command = args[0]
        self.assertEqual(command[:4], ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand"])
        self.assertEqual(kwargs, {"check": True, "timeout": 15})
        script = decode_script(command)
        self.assertIn("<text>Aktion &lt;ok&gt; &amp; &#x27;fertig&#x27;</text>", script)
        self.assertIn("<text>Zeile 1\nZeile 2</text>", script)
        self.assertIn("ToastNotificationManager", script)

    def test_toast_uses_hidden_options_on_windows(self):
        with patch("notifications.subprocess.run") as run, patch.object(sys, "platform", "win32"), \
                patch("executor.hidden_process_options", return_value={"creationflags": 123}):
            notifications.toast("T", "M")
        self.assertEqual(run.call_args.kwargs, {"check": True, "timeout": 15, "creationflags": 123})

    def test_toast_failure(self):
        with patch("notifications.subprocess.run", side_effect=subprocess.CalledProcessError(1, "powershell")):
            with self.assertRaisesRegex(RuntimeError, "Windows-Benachrichtigung fehlgeschlagen"):
                notifications.toast("T", "M")


class PopupTests(unittest.TestCase):
    def test_parse_popup_options_defaults(self):
        self.assertEqual(
            notifications.parse_popup_options(),
            {"duration": 5.0, "width": 380, "height": 120, "position": "top_right", "style": "dark",
             "bar": True, "center": False, "fullscreen": False},
        )

    def test_parse_popup_options_values(self):
        self.assertEqual(
            notifications.parse_popup_options(2.5, "640, 200", "center", "blue",
                                              bar="off", center="on", fullscreen="on"),
            {"duration": 2.5, "width": 640, "height": 200, "position": "center", "style": "blue",
             "bar": False, "center": True, "fullscreen": True},
        )

    def test_parse_popup_flags(self):
        self.assertTrue(notifications._parse_flag(True, "Test"))
        self.assertFalse(notifications._parse_flag("off", "Test"))
        self.assertTrue(notifications._parse_flag("Ein", "Test"))
        with self.assertRaisesRegex(ValueError, "Test muss An oder Aus sein"):
            notifications._parse_flag("vielleicht", "Test")

    def test_parse_popup_options_comma_duration(self):
        self.assertEqual(notifications.parse_popup_duration("2,5"), 2.5)

    def test_parse_popup_options_invalid(self):
        for kwargs, pattern in [
            ({"size": "380"}, "Popup-Größe"),
            ({"size": "abc,120"}, "Popup-Größe"),
            ({"size": "100,50"}, "Popup-Größe"),
            ({"duration": "0"}, "Popup-Dauer"),
            ({"duration": "601"}, "Popup-Dauer"),
            ({"duration": "viel"}, "Popup-Dauer"),
            ({"position": "middle"}, "Popup-Position"),
            ({"style": "neon"}, "Popup-Stil"),
        ]:
            with self.subTest(kwargs=kwargs):
                with self.assertRaisesRegex(ValueError, pattern):
                    notifications.parse_popup_options(**kwargs)

    def test_popup_geometry_positions(self):
        area = (0, 0, 1920, 1040)
        expected = {
            "top_right": (1516, 24),
            "top_left": (24, 24),
            "bottom_right": (1516, 896),
            "bottom_left": (24, 896),
            "center": (770, 460),
        }
        for position, point in expected.items():
            with self.subTest(position=position):
                self.assertEqual(notifications.popup_geometry(380, 120, position, area), point)

    def test_popup_geometry_keeps_window_on_screen(self):
        self.assertEqual(notifications.popup_geometry(380, 120, "bottom_right", (0, 0, 300, 100)), (0, 0))
        self.assertEqual(notifications.popup_geometry(380, 120, "center", (100, 50, 300, 100)), (100, 50))

    def test_popup_calls_display_with_parsed_options(self):
        fake_tk = types.ModuleType("tkinter")
        with patch.dict(sys.modules, {"tkinter": fake_tk}), patch("notifications._display_popup") as display:
            notifications.popup("Titel", "Text", duration=2, size="300,100", position="center", style="light",
                                 bar="off", center="on", fullscreen="off")
        display.assert_called_once_with(
            fake_tk, "Titel", "Text",
            {"duration": 2.0, "width": 300, "height": 100, "position": "center", "style": "light",
             "bar": False, "center": True, "fullscreen": False},
        )

    def test_popup_without_tkinter(self):
        with patch.dict(sys.modules, {"tkinter": None}):
            with self.assertRaisesRegex(RuntimeError, "Popup nicht verfügbar"):
                notifications.popup("T", "M")

    def test_popup_failure(self):
        with patch.dict(sys.modules, {"tkinter": types.ModuleType("tkinter")}), \
                patch("notifications._display_popup", side_effect=OSError("kein Bildschirm")):
            with self.assertRaisesRegex(RuntimeError, "Popup konnte nicht angezeigt werden"):
                notifications.popup("T", "M")


if __name__ == "__main__":
    unittest.main(verbosity=2)
