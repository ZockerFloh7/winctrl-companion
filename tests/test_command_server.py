"""GET /screenshot/last on the real command server (ephemeral port, no actions run)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app

TOKEN = "test-token"


class ScreenshotEndpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.record = {}
        reader = patch("app.store.read", side_effect=lambda name, default: self.record if name == app.LAST_SCREENSHOT_FILE else default)
        reader.start()
        self.addCleanup(reader.stop)
        self.server = app.CommandServer(("127.0.0.1", 0), app.Handler)
        self.server.config = {"token": TOKEN, "ip_whitelist_enabled": False, "ip_whitelist": []}
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, token=TOKEN):
        url = f"http://127.0.0.1:{self.server.server_address[1]}{path}"
        request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token} if token else {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def write_image(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data)
        self.record = {"path": path, "time": "2026-11-29T12:00:00", "width": 2, "height": 1}
        return path

    def test_serves_last_png(self):
        self.write_image("shot.png", b"\x89PNG-daten")
        status, headers, body = self.get("/screenshot/last")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"\x89PNG-daten")
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-WinCtrl-Screenshot-Time"], "2026-11-29T12:00:00")

    def test_token_as_query_parameter_and_jpeg(self):
        self.write_image("shot.jpg", b"jpeg")
        status, headers, body = self.get("/screenshot/last?token=" + TOKEN, token=None)
        self.assertEqual((status, headers["Content-Type"], body), (200, "image/jpeg", b"jpeg"))

    def test_requires_token(self):
        self.write_image("shot.png", b"geheim")
        for token in (None, "falsch"):
            with self.subTest(token=token):
                status, _, body = self.get("/screenshot/last", token=token)
                self.assertEqual(status, 403)
                self.assertNotIn(b"geheim", body)

    def test_not_found_without_screenshot(self):
        status, _, body = self.get("/screenshot/last")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["response"], "Noch kein Screenshot vorhanden")

    def test_not_found_when_file_deleted(self):
        os.remove(self.write_image("shot.png", b"weg"))
        self.assertEqual(self.get("/screenshot/last")[0], 404)

    def test_only_image_files_are_served(self):
        self.write_image("settings.json", b'{"token": "x"}')
        status, _, body = self.get("/screenshot/last")
        self.assertEqual(status, 404)
        self.assertNotIn(b"token", body)

    def run_action(self, takes_screenshot):
        action = {"id": "a1", "name": "Bild", "trigger": "/bild", "enabled": True, "blockly": {}}

        def fake_worker(jid, action, config, source):
            if takes_screenshot:
                self.write_image("shot.png", b"neu")
                with open(os.path.join(self.dir, app.LAST_SCREENSHOT_FILE), "w", encoding="utf-8") as f:
                    json.dump(self.record, f)
            with app.jobs_lock:
                app.jobs[jid].update(state="done", return_value="fertig")
            with app.active_process_lock:
                app.active_job_id = None

        with patch("app.store.actions", return_value=[action]), patch("app.store.DATA", Path(self.dir)), \
                patch("app.run_worker_process", side_effect=fake_worker):
            status, _, body = self.get("/bild")
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_action_reports_new_screenshot(self):
        data = self.run_action(takes_screenshot=True)
        self.assertEqual(data["return_value"], "fertig")
        self.assertEqual(data["screenshot"], {"url": "/screenshot/last", "time": "2026-11-29T12:00:00", "width": 2, "height": 1})

    def test_action_without_screenshot_has_no_flag(self):
        self.write_image("alt.png", b"alt")
        with open(os.path.join(self.dir, app.LAST_SCREENSHOT_FILE), "w", encoding="utf-8") as f:
            json.dump(self.record, f)
        self.assertNotIn("screenshot", self.run_action(takes_screenshot=False))

    def test_trigger_is_reserved(self):
        action = {"id": "1", "name": "Bild", "trigger": "/screenshot/last", "enabled": True, "blockly": {}}
        with self.assertRaisesRegex(ValueError, "reserviert"):
            app.validate(action, [])


if __name__ == "__main__":
    unittest.main()
