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
import api_actions
import command_server
import job_runtime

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
        self.server = command_server.CommandServer(("127.0.0.1", 0), command_server.Handler)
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

    def test_security_headers_on_json_and_screenshot(self):
        status, headers, _ = self.get("/ping")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.write_image("shot.png", b"\x89PNG")
        status, headers, _ = self.get("/screenshot/last")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")

    def run_action(self, takes_screenshot):
        action = {"id": "a1", "name": "Bild", "trigger": "/bild", "enabled": True, "blockly": {}}

        def fake_worker(jid, action, config, source):
            if takes_screenshot:
                self.write_image("shot.png", b"neu")
                with open(os.path.join(self.dir, app.LAST_SCREENSHOT_FILE), "w", encoding="utf-8") as f:
                    json.dump(self.record, f)
            with job_runtime.jobs_lock:
                job_runtime.jobs[jid].update(state="done", return_value="fertig")
            with job_runtime.active_process_lock:
                job_runtime.active_job_id = None

        with patch("app.store.actions", return_value=[action]), patch("app.store.DATA", Path(self.dir)), \
                patch("job_runtime.run_worker_process", side_effect=fake_worker):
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
            api_actions.validate(action, [])


class TestRunStateTests(unittest.TestCase):
    """Testlauf aus der Aktionsliste nutzt den aktuellen Stand, nicht nur den gespeicherten."""

    def setUp(self):
        self.client = app.app.test_client()
        self.headers = {"X-WinCtrl-Key": app.ADMIN_KEY}
        self.base = "http://127.0.0.1:5050"
        old_job = job_runtime.active_job_id
        self.addCleanup(setattr, job_runtime, "active_job_id", old_job)

    def test_timeout_from_request_is_used_without_saving(self):
        saved = {"id": "a1", "name": "Bild", "trigger": "/bild", "enabled": True,
                 "timeout_minutes": 1, "blockly": {"blocks": {"blocks": []}}}
        captured = {}

        def fake_worker(jid, action, config, source):
            captured.update(action)
            with job_runtime.active_process_lock:
                job_runtime.active_job_id = None

        with patch("app.store.actions", side_effect=lambda: [dict(saved)]), \
                patch("job_runtime.run_worker_process", side_effect=fake_worker), \
                patch("app.store.write") as write:
            r = self.client.post("/api/actions/a1/test", base_url=self.base, headers=self.headers,
                                 json={"timeout_minutes": 7, "blockly": {"blocks": {"blocks": ["neu"]}}})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(captured["timeout_minutes"], 7)
        self.assertEqual(captured["blockly"], {"blocks": {"blocks": ["neu"]}})
        self.assertEqual(saved["timeout_minutes"], 1)
        write.assert_not_called()
        job_runtime.jobs.pop(r.get_json()["id"], None)


class TrayStatusTests(unittest.TestCase):
    def setUp(self):
        old_job = job_runtime.active_job_id
        self.addCleanup(setattr, job_runtime, "active_job_id", old_job)
        self.addCleanup(lambda: job_runtime.jobs.pop("tray-job", None))

    def test_idle_shows_ready(self):
        job_runtime.active_job_id = None
        self.assertEqual(app.tray_status_text(), "WinCtrl – bereit")

    def test_running_shows_action_name(self):
        with job_runtime.jobs_lock:
            job_runtime.jobs["tray-job"] = {"action_id": "a1", "state": "running"}
        job_runtime.active_job_id = "tray-job"
        with patch("app.store.actions", return_value=[{"id": "a1", "name": "Netflix"}]):
            self.assertEqual(app.tray_status_text(), "WinCtrl – Netflix läuft")


if __name__ == "__main__":
    unittest.main()
