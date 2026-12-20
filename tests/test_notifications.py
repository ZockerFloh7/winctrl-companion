"""Windows toast helper tests; PowerShell is mocked and never started."""
import base64
import subprocess
import sys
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
