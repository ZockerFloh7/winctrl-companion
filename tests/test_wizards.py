"""Editor wizard helpers and endpoints; no real cursor, windows or screen overlay."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import screen_overlay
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


class SelectionTests(unittest.TestCase):
    def test_area_text_from_region(self):
        with patch("wizards.select_region", return_value=(10, 20, 300, 400)) as select:
            self.assertEqual(wizards.area_text(5), "10,20,300,400")
        select.assert_called_once_with(5)

    def test_select_point_uses_overlay(self):
        with patch("screen_overlay.pick_point", return_value=(7, 8)) as pick:
            self.assertEqual(wizards.select_point(9), (7, 8))
        pick.assert_called_once_with(timeout=9)

    def test_select_region_uses_overlay(self):
        with patch("screen_overlay.select_region", return_value=(1, 2, 3, 4)) as select:
            self.assertEqual(wizards.select_region(9), (1, 2, 3, 4))
        select.assert_called_once_with(timeout=9)

    def test_cancel_wait_stops_overlay(self):
        with patch("screen_overlay.cancel") as cancel:
            wizards.cancel_wait()
        cancel.assert_called_once_with()

    def test_cancelled_exception_is_shared(self):
        self.assertIs(wizards.WaitCancelled, screen_overlay.OverlayCancelled)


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
        with patch("wizards.select_point", return_value=(5, 6)) as select:
            r = self.client.post("/api/wizard/pointer/capture", json={}, base_url=self.base)
        self.assertEqual(r.status_code, 403)
        select.assert_not_called()

    def test_capture_endpoint(self):
        with patch("wizards.select_point", return_value=(5, 6)):
            r = self.client.post("/api/wizard/pointer/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "x": 5, "y": 6})

    def test_capture_timeout(self):
        with patch("wizards.select_point", side_effect=TimeoutError("Zeitüberschreitung bei der Auswahl.")):
            r = self.client.post("/api/wizard/pointer/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 408)
        self.assertEqual(r.get_json(), {"error": "Zeitüberschreitung bei der Auswahl."})

    def test_capture_cancelled(self):
        with patch("wizards.select_point", side_effect=wizards.WaitCancelled("Aufnahme abgebrochen.")):
            r = self.client.post("/api/wizard/pointer/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json(), {"error": "Aufnahme abgebrochen."})

    def test_area_capture_endpoint(self):
        with patch("wizards.area_text", return_value="10,20,300,400") as capture:
            r = self.client.post("/api/wizard/area/capture", json={}, headers=self.headers, base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "area": "10,20,300,400"})
        capture.assert_called_once_with()

    def test_area_capture_endpoint_errors(self):
        cases = [
            (TimeoutError("Zeitüberschreitung bei der Auswahl."), 408),
            (ValueError("Der gewählte Bereich ist zu klein."), 400),
            (RuntimeError("kaputt"), 500),
            (wizards.WaitCancelled("Aufnahme abgebrochen."), 409),
        ]
        for error, status in cases:
            with self.subTest(status=status):
                with patch("wizards.area_text", side_effect=error):
                    r = self.client.post("/api/wizard/area/capture", json={}, headers=self.headers, base_url=self.base)
                self.assertEqual(r.status_code, status)
                self.assertEqual(r.get_json(), {"error": str(error)})

    def test_area_capture_requires_session_key(self):
        with patch("wizards.area_text", return_value="1,2,3,4") as capture:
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
            (TimeoutError("Zeitüberschreitung bei der Auswahl."), 408),
            (ValueError("Der gewählte Bereich ist zu klein."), 400),
            (RuntimeError("Bildschirmaufnahme fehlgeschlagen"), 500),
            (wizards.WaitCancelled("Aufnahme abgebrochen."), 409),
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
        with patch("api_actions.find", return_value={"id": "a1", "name": "Test", "blockly": {}, "timeout_minutes": None}):
            r = self.client.get("/editor/a1", base_url=self.base)
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'id="wizardBar"', r.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
