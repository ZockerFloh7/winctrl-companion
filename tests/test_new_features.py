"""Backup/Restore, update check and action parameters."""
import io
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import api_actions
import api_settings
import app
import command_server
import job_runtime


def make_config(**overrides):
    base = dict(
        host="0.0.0.0", port=8085, token="tok", log_level="INFO",
        allow_dangerous_actions=False, action_timeout_minutes=1,
        ip_whitelist_enabled=False, ip_whitelist=[],
    )
    base.update(overrides)
    return base


def sample_action(action_id="a1", trigger="/bild", name="Bild"):
    return {
        "id": action_id, "name": name, "trigger": trigger, "enabled": True,
        "category": "", "timeout_minutes": 1,
        "blockly": {"blocks": {"languageVersion": 0, "blocks": [{"type": "winctrl_when"}]}},
    }


class ParameterExecutorTests(unittest.TestCase):
    def plan(self, name, default):
        return {"blocks": {"blocks": [{
            "type": "winctrl_when",
            "next": {"block": {
                "type": "winctrl_return_value",
                "inputs": {"TEXT": {"block": {
                    "type": "winctrl_param",
                    "fields": {"NAME": name, "DEFAULT": default},
                }}},
            }},
        }]}}

    def run_plan(self, action):
        from executor import execute_plan

        return execute_plan(action, {"action_timeout_minutes": 1}, lambda level, text: None)

    def test_uses_passed_parameter(self):
        action = {"blockly": self.plan("title", "Standard"), "params": {"title": "Haus"}}
        self.assertEqual(self.run_plan(action), "Haus")

    def test_uses_default_when_parameter_missing(self):
        action = {"blockly": self.plan("title", "Standard"), "params": {}}
        self.assertEqual(self.run_plan(action), "Standard")

    def test_without_params_field(self):
        action = {"blockly": self.plan("title", "Standard")}
        self.assertEqual(self.run_plan(action), "Standard")


class ParameterApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.headers = {"X-WinCtrl-Key": app.ADMIN_KEY}
        self.base = "http://127.0.0.1:5050"
        old_job = job_runtime.active_job_id
        self.addCleanup(setattr, job_runtime, "active_job_id", old_job)

    def test_test_endpoint_passes_params_to_worker(self):
        saved = sample_action()
        captured = {}

        def fake_worker(jid, action, config, source):
            captured.update(action)
            with job_runtime.active_process_lock:
                job_runtime.active_job_id = None

        with patch("app.store.actions", side_effect=lambda: [dict(saved)]), \
                patch("job_runtime.run_worker_process", side_effect=fake_worker), \
                patch("app.store.write") as write:
            r = self.client.post("/api/actions/a1/test", base_url=self.base, headers=self.headers,
                                 json={"params": {"title": "Haus", "mode": 2}})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(captured["params"], {"title": "Haus", "mode": "2"})
        write.assert_not_called()
        job_runtime.jobs.pop(r.get_json()["id"], None)


class CommandServerParamTests(unittest.TestCase):
    def test_query_parameters_reach_worker(self):
        captured = {}

        def fake_worker(jid, action, config, source):
            captured.update(action)
            with job_runtime.jobs_lock:
                job_runtime.jobs[jid].update(state="done", return_value="OK")
            with job_runtime.active_process_lock:
                job_runtime.active_job_id = None

        server = command_server.CommandServer(("127.0.0.1", 0), command_server.Handler)
        server.config = make_config(token="t")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        old_job = job_runtime.active_job_id
        self.addCleanup(setattr, job_runtime, "active_job_id", old_job)
        with patch("app.store.actions", side_effect=lambda: [sample_action(trigger="/netflix")]), \
                patch("job_runtime.run_worker_process", side_effect=fake_worker):
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_address[1]}/netflix?title=Haus&mode=1",
                headers={"Authorization": "Bearer t"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                json.load(resp)
        self.assertEqual(captured["params"], {"title": "Haus", "mode": "1"})
        self.assertNotIn("params", sample_action())


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.headers = {"X-WinCtrl-Key": app.ADMIN_KEY}
        self.base = "http://127.0.0.1:5050"

    def test_download_contains_actions_and_settings(self):
        action = sample_action()
        cfg = make_config(port=9000)
        with patch("app.store.actions", return_value=[action]), patch("app.store.settings", return_value=cfg):
            r = self.client.get("/api/backup", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        data = json.loads(r.get_data(as_text=True))
        self.assertEqual(data["format"], "winctrl-backup")
        self.assertEqual(data["actions"], [action])
        self.assertEqual(data["settings"], cfg)

    def test_restore_writes_actions_and_applies_settings(self):
        action = sample_action()
        backup = {"format": "winctrl-backup", "actions": [action], "settings": {"port": 9000, "token": "neu"}}
        current = make_config()
        with patch("app.store.settings", return_value=dict(current)), \
                patch("app.store.write") as write, \
                patch("command_server.apply") as apply:
            r = self.client.post("/api/backup/restore", base_url=self.base, headers=self.headers, json=backup)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "actions": 1})
        write.assert_called_once_with("actions.json", [action])
        applied = apply.call_args.args[0]
        self.assertEqual(applied["port"], 9000)
        self.assertEqual(applied["token"], "neu")
        self.assertEqual(applied["log_level"], "INFO")

    def test_restore_rejects_unknown_format(self):
        backup = {"format": "etwas-anderes", "actions": []}
        with patch("app.store.write") as write, patch("command_server.apply") as apply:
            r = self.client.post("/api/backup/restore", base_url=self.base, headers=self.headers, json=backup)
        self.assertEqual(r.status_code, 400)
        write.assert_not_called()
        apply.assert_not_called()

    def test_restore_rejects_duplicate_trigger(self):
        backup = {"format": "winctrl-backup", "actions": [
            sample_action("a1", "/bild", "Eins"), sample_action("a2", "/bild", "Zwei")]}
        with patch("app.store.write") as write, patch("command_server.apply") as apply:
            r = self.client.post("/api/backup/restore", base_url=self.base, headers=self.headers, json=backup)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Trigger schon vergeben", r.get_json()["error"])
        write.assert_not_called()
        apply.assert_not_called()

    def test_restore_rejects_invalid_settings(self):
        backup = {"format": "winctrl-backup", "actions": [], "settings": {"port": 5050}}
        with patch("app.store.settings", return_value=make_config()), \
                patch("app.store.write") as write, patch("command_server.apply") as apply:
            r = self.client.post("/api/backup/restore", base_url=self.base, headers=self.headers, json=backup)
        self.assertEqual(r.status_code, 400)
        write.assert_not_called()
        apply.assert_not_called()

    def test_restore_needs_session_key(self):
        r = self.client.post("/api/backup/restore", base_url=self.base, json={"actions": []})
        self.assertEqual(r.status_code, 403)


class UpdateCheckTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.base = "http://127.0.0.1:5050"
        api_settings._update_cache.update(time=0.0, data=None)
        self.addCleanup(lambda: api_settings._update_cache.update(time=0.0, data=None))

    class FakeResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_release(self, tag):
        return self.FakeResponse(json.dumps({"tag_name": tag, "html_url": "https://example.invalid/release"}).encode())

    def test_newer_release_is_reported(self):
        with patch("api_settings.urllib.request.urlopen", return_value=self.fake_release("v9.9.9")):
            r = self.client.get("/api/update-check", base_url=self.base)
        data = r.get_json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["update_available"])
        self.assertEqual(data["latest"], "9.9.9")
        self.assertEqual(data["current"], app.__version__)

    def test_same_release_is_current(self):
        with patch("api_settings.urllib.request.urlopen", return_value=self.fake_release("v0.0.1")):
            r = self.client.get("/api/update-check", base_url=self.base)
        data = r.get_json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["update_available"])

    def test_network_error_is_reported(self):
        with patch("api_settings.urllib.request.urlopen", side_effect=OSError("offline")):
            r = self.client.get("/api/update-check", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertFalse(data["ok"])
        self.assertIn("nicht erreichbar", data["error"])


if __name__ == "__main__":
    unittest.main()
