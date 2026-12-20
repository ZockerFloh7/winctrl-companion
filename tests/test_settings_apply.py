"""Settings apply behavior and generic 500 error responses."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app


def make_config(**overrides):
    base = dict(
        host="0.0.0.0", port=8085, token="tok", log_level="INFO",
        allow_dangerous_actions=False, action_timeout_minutes=1,
        ip_whitelist_enabled=False, ip_whitelist=[],
    )
    base.update(overrides)
    return base


class ApplyTests(unittest.TestCase):
    def setUp(self):
        fake = Mock()
        fake.config = make_config()
        self.fake = fake
        original_server, original_thread = app.server, app.server_thread
        self.addCleanup(lambda: (setattr(app, "server", original_server),
                                 setattr(app, "server_thread", original_thread)))
        app.server = fake
        app.server_thread = Mock()

    def test_log_level_and_whitelist_keep_listener(self):
        new = make_config(log_level="DEBUG", action_timeout_minutes=5, ip_whitelist=["10.0.0.1"])
        with patch("app.bind") as bind, patch("app.store.write") as write, \
                patch("app.logging.getLogger") as logger:
            app.apply(new)
        bind.assert_not_called()
        self.fake.shutdown.assert_not_called()
        self.assertIs(app.server, self.fake)
        self.assertEqual(app.server.config["log_level"], "DEBUG")
        self.assertEqual(app.server.config["ip_whitelist"], ["10.0.0.1"])
        write.assert_called_once_with("settings.json", new)
        logger.return_value.setLevel.assert_called_once_with("DEBUG")

    def test_port_change_rebinds(self):
        new = make_config(port=8086)
        with patch("app.bind") as bind, patch("app.store.write"), patch("app.logging.getLogger"):
            app.apply(new)
        self.fake.shutdown.assert_called_once_with()
        self.fake.server_close.assert_called_once_with()
        bind.assert_called_once_with(new)

    def test_token_change_rebinds(self):
        new = make_config(token="neu")
        with patch("app.bind") as bind, patch("app.store.write"), patch("app.logging.getLogger"):
            app.apply(new)
        bind.assert_called_once_with(new)

    def test_failed_rebind_restores_old_binding(self):
        old = make_config(port=8085)
        self.fake.config = old
        new = make_config(port=8086)
        calls = []

        def fake_bind(cfg):
            calls.append(dict(cfg))
            if len(calls) == 1:
                raise OSError("Port belegt")

        with patch("app.bind", side_effect=fake_bind), patch("app.store.write") as write, \
                patch("app.logging.getLogger"), patch("app.logging.exception"):
            with self.assertRaises(OSError):
                app.apply(new)
        self.assertEqual(calls, [new, old])
        write.assert_not_called()


class ErrorHandlerTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.base = "http://127.0.0.1:5050"

    def test_internal_error_hides_details(self):
        with patch("app.store.settings", side_effect=RuntimeError(r"Pfad C:\geheim\kaputt")), \
                patch("app.logging.exception"):
            r = self.client.get("/api/settings", base_url=self.base)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.get_json(), {"error": "Interner Serverfehler. Details stehen im Log."})
        self.assertNotIn("geheim", r.get_data(as_text=True))

    def test_value_error_stays_bad_request(self):
        with patch("app.store.settings", side_effect=ValueError("Ungültiger Wert")):
            r = self.client.get("/api/settings", base_url=self.base)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json(), {"error": "Ungültiger Wert"})

    def test_not_found_keeps_message(self):
        from werkzeug.exceptions import NotFound

        with patch("app.find", side_effect=NotFound("Aktion nicht gefunden")), patch("app.logging.warning"):
            r = self.client.get("/editor/fehlt", base_url=self.base)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.get_json(), {"error": "Aktion nicht gefunden"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
