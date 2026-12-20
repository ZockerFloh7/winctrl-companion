"""Editor wizard helpers and endpoints; no real cursor, windows or key presses."""
import ctypes
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import wizards


class PointerTests(unittest.TestCase):
    def setUp(self):
        self.gui = types.ModuleType("pyautogui")
        self.gui.position = Mock(return_value=types.SimpleNamespace(x=120.0, y=340.0))
        self.gui.getAllTitles = Mock(return_value=["Editor - demo.txt", "", "  cmd  ", "Editor - demo.txt"])
        modules = patch.dict(sys.modules, {"pyautogui": self.gui})
        modules.start()
        self.addCleanup(modules.stop)

    def test_pointer_position(self):
        self.assertEqual(wizards.pointer_position(), (120, 340))

    def test_window_titles_cleaned_sorted_unique(self):
        self.assertEqual(wizards.window_titles(), ["cmd", "Editor - demo.txt"])

    def test_wait_for_f8_returns_position(self):
        user32 = types.SimpleNamespace(GetAsyncKeyState=Mock(side_effect=[0, 0, 0x8000]))
        win = types.SimpleNamespace(user32=user32)
        with patch.object(ctypes, "windll", win, create=True), patch.object(wizards.time, "sleep") as sleep:
            self.assertEqual(wizards.wait_for_f8(timeout=10, poll=0), (120, 340))
        self.assertEqual(user32.GetAsyncKeyState.call_count, 3)
        self.assertTrue(all(call.args == (0x77,) for call in user32.GetAsyncKeyState.call_args_list))
        self.assertEqual(sleep.call_count, 1)

    def test_wait_for_f8_ignores_key_held_at_start(self):
        user32 = types.SimpleNamespace(GetAsyncKeyState=Mock(side_effect=[0x8000, 0, 0, 0x8000]))
        win = types.SimpleNamespace(user32=user32)
        with patch.object(ctypes, "windll", win, create=True), patch.object(wizards.time, "sleep") as sleep:
            self.assertEqual(wizards.wait_for_f8(timeout=10, poll=0), (120, 340))
        self.assertEqual(user32.GetAsyncKeyState.call_count, 4)
        self.assertEqual(sleep.call_count, 2)

    def test_wait_for_f8_timeout(self):
        user32 = types.SimpleNamespace(GetAsyncKeyState=Mock(return_value=0))
        win = types.SimpleNamespace(user32=user32)
        clock = [0.0]

        def monotonic():
            clock[0] += 1.0
            return clock[0]

        with patch.object(ctypes, "windll", win, create=True), \
                patch.object(wizards.time, "monotonic", side_effect=monotonic), \
                patch.object(wizards.time, "sleep"):
            with self.assertRaisesRegex(TimeoutError, "F8"):
                wizards.wait_for_f8(timeout=2)
        user32.GetAsyncKeyState.assert_called_once_with(0x77)


class AreaTests(unittest.TestCase):
    def test_area_from_two_corners(self):
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (300, 400)]):
            self.assertEqual(wizards.wait_for_f8_area(5), "10,20,300,400")

    def test_area_accepts_reversed_corners(self):
        with patch("wizards.wait_for_f8", side_effect=[(300, 400), (10, 20)]):
            self.assertEqual(wizards.wait_for_f8_area(5), "10,20,300,400")

    def test_area_too_small(self):
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (13, 20)]):
            with self.assertRaisesRegex(ValueError, "zu klein"):
                wizards.wait_for_f8_area(5)

    def test_area_timeouts_name_the_corner(self):
        with patch("wizards.wait_for_f8", side_effect=TimeoutError("F8 wurde nicht gedrückt.")):
            with self.assertRaisesRegex(TimeoutError, "Erste Ecke"):
                wizards.wait_for_f8_area(5)
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), TimeoutError("F8 wurde nicht gedrückt.")]):
            with self.assertRaisesRegex(TimeoutError, "Zweite Ecke"):
                wizards.wait_for_f8_area(5)


class WizardEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.headers = {"X-WinCtrl-Key": app.ADMIN_KEY}
        self.base = "http://127.0.0.1:5050"

    def test_pointer_endpoint(self):
        with patch("wizards.pointer_position", return_value=(12, 34)):
            r = self.client.get("/api/wizard/pointer", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "x": 12, "y": 34})

    def test_pointer_endpoint_error(self):
        with patch("wizards.pointer_position", side_effect=RuntimeError("kein Zugriff")):
            r = self.client.get("/api/wizard/pointer", base_url=self.base)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.get_json(), {"error": "kein Zugriff"})

    def test_windows_endpoint(self):
        with patch("wizards.window_titles", return_value=["Editor", "cmd"]):
            r = self.client.get("/api/wizard/windows", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "titles": ["Editor", "cmd"]})

    def test_capture_requires_session_key(self):
        with patch("wizards.wait_for_f8", return_value=(5, 6)):
            r = self.client.post("/api/wizard/pointer/capture", json={}, base_url=self.base)
        self.assertEqual(r.status_code, 403)

    def test_capture_endpoint(self):
        with patch("wizards.wait_for_f8", return_value=(5, 6)):
            r = self.client.post("/api/wizard/pointer/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "x": 5, "y": 6})

    def test_capture_timeout(self):
        with patch("wizards.wait_for_f8", side_effect=TimeoutError("F8 wurde nicht gedrückt.")):
            r = self.client.post("/api/wizard/pointer/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 408)
        self.assertEqual(r.get_json(), {"error": "F8 wurde nicht gedrückt."})

    def test_area_capture_endpoint(self):
        with patch("wizards.wait_for_f8_area", return_value="10,20,300,400") as capture:
            r = self.client.post("/api/wizard/area/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "area": "10,20,300,400"})
        capture.assert_called_once_with()

    def test_area_capture_endpoint_errors(self):
        cases = [
            (TimeoutError("Erste Ecke: F8 wurde nicht gedrückt."), 408),
            (ValueError("Der gewählte Bereich ist zu klein."), 400),
            (RuntimeError("kaputt"), 500),
        ]
        for error, status in cases:
            with self.subTest(status=status):
                with patch("wizards.wait_for_f8_area", side_effect=error):
                    r = self.client.post("/api/wizard/area/capture", json={}, headers=self.headers, base_url=self.base)
                self.assertEqual(r.status_code, status)
                self.assertEqual(r.get_json(), {"error": str(error)})

    def test_area_capture_requires_session_key(self):
        with patch("wizards.wait_for_f8_area", return_value="1,2,3,4") as capture:
            r = self.client.post("/api/wizard/area/capture", json={}, base_url=self.base)
        self.assertEqual(r.status_code, 403)
        capture.assert_not_called()

    def test_image_capture_endpoint(self):
        with patch("vision.capture_reference", return_value=r"C:\WinCtrl\data\images\vorlage.png") as capture:
            r = self.client.post("/api/wizard/image/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "path": r"C:\WinCtrl\data\images\vorlage.png"})
        capture.assert_called_once_with(app.store.DATA)

    def test_image_capture_endpoint_errors(self):
        cases = [
            (TimeoutError("Erste Ecke: F8 wurde nicht gedrückt."), 408),
            (ValueError("Der gewählte Bereich ist zu klein."), 400),
            (RuntimeError("Bildschirmaufnahme fehlgeschlagen"), 500),
        ]
        for error, status in cases:
            with self.subTest(status=status):
                with patch("vision.capture_reference", side_effect=error):
                    r = self.client.post("/api/wizard/image/capture", json={}, headers=self.headers, base_url=self.base)
                self.assertEqual(r.status_code, status)
                self.assertEqual(r.get_json(), {"error": str(error)})

    def test_image_capture_requires_session_key(self):
        with patch("vision.capture_reference", return_value="x") as capture:
            r = self.client.post("/api/wizard/image/capture", json={}, base_url=self.base)
        self.assertEqual(r.status_code, 403)
        capture.assert_not_called()

    def test_template_list_endpoint(self):
        images = [{"name": "vorlage_a.png", "path": r"C:\WinCtrl\data\images\vorlage_a.png", "modified": 1.0}]
        with patch("vision.list_references", return_value=images) as listed:
            r = self.client.get("/api/wizard/images", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "images": images})
        listed.assert_called_once_with(app.store.DATA)

    def test_template_file_endpoint(self):
        import tempfile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "images"
        folder.mkdir()
        (folder / "vorlage_a.png").write_bytes(b"\x89PNG-bild")
        with patch.object(app.store, "DATA", Path(temp.name)):
            r = self.client.get("/api/wizard/images/vorlage_a.png", base_url=self.base)
            missing = self.client.get("/api/wizard/images/fehlt.png", base_url=self.base)
            bad = self.client.get("/api/wizard/images/notiz.txt", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, b"\x89PNG-bild")
        self.assertEqual(r.headers["Content-Type"], "image/png")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(bad.status_code, 404)

    def test_template_delete_endpoint(self):
        import tempfile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "images"
        folder.mkdir()
        (folder / "vorlage_a.png").write_bytes(b"x")
        with patch.object(app.store, "DATA", Path(temp.name)):
            denied = self.client.delete("/api/wizard/images/vorlage_a.png", base_url=self.base)
            r = self.client.delete("/api/wizard/images/vorlage_a.png", headers=self.headers, base_url=self.base)
            again = self.client.delete("/api/wizard/images/vorlage_a.png", headers=self.headers, base_url=self.base)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True})
        self.assertFalse((folder / "vorlage_a.png").exists())
        self.assertEqual(again.status_code, 404)

    def test_editor_has_wizard_bar(self):
        with patch("app.find", return_value={"id": "a1", "name": "Test", "blockly": {}, "timeout_minutes": None}):
            r = self.client.get("/editor/a1", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'id="wizardBar"', r.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
