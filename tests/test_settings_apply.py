"""Settings apply behavior and generic 500 error responses."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import command_server as cs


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
        original_server, original_thread = cs.server, cs.server_thread
        self.addCleanup(lambda: (setattr(cs, "server", original_server),
                                 setattr(cs, "server_thread", original_thread)))
        cs.server = fake
        cs.server_thread = Mock()

    def test_log_level_and_whitelist_keep_listener(self):
        new = make_config(log_level="DEBUG", action_timeout_minutes=5, ip_whitelist=["10.0.0.1"])
        with patch("command_server.bind") as bind, patch("app.store.write") as write, \
                patch("app.logging.getLogger") as logger:
            cs.apply(new)
        bind.assert_not_called()
        self.fake.shutdown.assert_not_called()
        self.assertIs(cs.server, self.fake)
        self.assertEqual(cs.server.config["log_level"], "DEBUG")
        self.assertEqual(cs.server.config["ip_whitelist"], ["10.0.0.1"])
        write.assert_called_once_with("settings.json", new)
        logger.return_value.setLevel.assert_called_once_with("DEBUG")

    def test_port_change_rebinds(self):
        new = make_config(port=8086)
        with patch("command_server.bind") as bind, patch("app.store.write"), patch("app.logging.getLogger"):
            cs.apply(new)
        self.fake.shutdown.assert_called_once_with()
        self.fake.server_close.assert_called_once_with()
        bind.assert_called_once_with(new)

    def test_token_change_rebinds(self):
        new = make_config(token="neu")
        with patch("command_server.bind") as bind, patch("app.store.write"), patch("app.logging.getLogger"):
            cs.apply(new)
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

        with patch("command_server.bind", side_effect=fake_bind), patch("app.store.write") as write, \
                patch("app.logging.getLogger"), patch("app.logging.exception"):
            with self.assertRaises(OSError):
                cs.apply(new)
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

        with patch("api_actions.find", side_effect=NotFound("Aktion nicht gefunden")), patch("app.logging.warning"):
            r = self.client.get("/editor/fehlt", base_url=self.base)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.get_json(), {"error": "Aktion nicht gefunden"})


class SecurityHeaderTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.base = "http://127.0.0.1:5050"

    def check_headers(self, r):
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertEqual(r.headers["Referrer-Policy"], "same-origin")
        csp = r.headers["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)

    def test_headers_on_pages_and_api(self):
        with patch("api_actions.store.actions", return_value=[]):
            for path in ("/", "/settings", "/api/actions"):
                with self.subTest(path=path):
                    r = self.client.get(path, base_url=self.base)
                    self.assertEqual(r.status_code, 200)
                    self.check_headers(r)

    def test_headers_on_error_response(self):
        r = self.client.get("/api/settings", base_url="http://evil.example")
        self.assertEqual(r.status_code, 403)
        self.check_headers(r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
