"""The web pages pass the version from version.py to the header."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from version import __version__


class VersionTests(unittest.TestCase):
    def test_version_format(self):
        self.assertRegex(__version__, r"^\d+(\.\d+){1,3}$")

    def test_pages_contain_version(self):
        import app

        client = app.app.test_client()
        expected = "window.winctrlVersion=" + json.dumps(__version__) + ";"
        for page in ("/", "/settings"):
            with self.subTest(page=page):
                response = client.get(page, base_url="http://127.0.0.1:5050")
                self.assertEqual(response.status_code, 200)
                self.assertIn(expected, response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
