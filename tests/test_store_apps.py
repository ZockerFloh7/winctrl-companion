"""Tests for the Store app helper; no PowerShell call and no real app start."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store_apps


class StoreAppsTests(unittest.TestCase):
    def setUp(self):
        store_apps._cache.update(time=0.0, apps=[])

    def test_parse_filters_win32_and_sorts(self):
        raw = (
            '[{"Name":"Netflix","AppID":"4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App"},'
            '{"Name":"Rechner","AppID":"Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},'
            '{"Name":"Editor","AppID":"C:\\\\Windows\\\\notepad.exe"}]'
        )
        apps = store_apps.parse_apps(raw)
        self.assertEqual([a["name"] for a in apps], ["Netflix", "Rechner"])
        self.assertEqual(apps[0]["id"], "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App")

    def test_parse_single_object(self):
        self.assertEqual(
            store_apps.parse_apps('{"Name":"Netflix","AppID":"A!App"}'),
            [{"id": "A!App", "name": "Netflix"}],
        )

    def test_parse_empty(self):
        for raw in ("", "   ", None, "null", "[]"):
            self.assertEqual(store_apps.parse_apps(raw), [])

    def test_launch(self):
        with patch("store_apps.subprocess.Popen") as popen:
            store_apps.launch("4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App")
            popen.assert_called_once_with(
                ["explorer.exe", "shell:appsFolder\\4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App"]
            )

    def test_launch_rejects_invalid(self):
        for value in ("", "calc.exe", "a!b shell:evil", "!App", "a!", None):
            with self.assertRaises(ValueError):
                store_apps.launch(value)

    def test_list_apps_filters_and_caches(self):
        result = Mock(returncode=0, stdout='[{"Name":"Netflix","AppID":"A!App"}]', stderr="")
        with patch("store_apps.subprocess.run", return_value=result) as run:
            self.assertEqual(store_apps.list_apps(), [{"id": "A!App", "name": "Netflix"}])
            store_apps.list_apps()
            self.assertEqual(run.call_count, 1)

    def test_list_apps_error(self):
        result = Mock(returncode=1, stdout="", stderr="boom")
        with patch("store_apps.subprocess.run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                store_apps.list_apps()


if __name__ == '__main__':
    unittest.main(verbosity=2)
