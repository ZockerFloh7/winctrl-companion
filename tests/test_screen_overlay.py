"""Screen overlay helpers; no real display, tkinter or Windows needed."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import screen_overlay


class HelperTests(unittest.TestCase):
    def test_rect_from_points_normalizes_corners_and_origin(self):
        self.assertEqual(screen_overlay.rect_from_points(300, 400, 10, 20, 100, 50), (110, 70, 400, 450))
        self.assertEqual(screen_overlay.rect_from_points(10, 20, 300, 400), (10, 20, 300, 400))

    def test_clamp(self):
        self.assertEqual(screen_overlay.clamp(5, 0, 3), 3)
        self.assertEqual(screen_overlay.clamp(-1, 0, 3), 0)
        self.assertEqual(screen_overlay.clamp(2, 0, 3), 2)

    def test_magnifier_crop_is_round_and_zoomed(self):
        from PIL import Image

        image = Image.new("RGB", (100, 80), "red")
        crop = screen_overlay.magnifier_crop(image, 50, 40, radius=10, zoom=3)
        self.assertEqual(crop.mode, "RGBA")
        self.assertEqual(crop.size, (60, 60))
        self.assertEqual(crop.getpixel((0, 0))[3], 0)
        self.assertEqual(crop.getpixel((30, 30))[3], 255)

    def test_magnifier_crop_clamps_to_image_edges(self):
        from PIL import Image

        image = Image.new("RGB", (30, 20), "blue")
        crop = screen_overlay.magnifier_crop(image, 0, 0, radius=10, zoom=2)
        self.assertEqual(crop.size, (40, 40))

    def test_cancel_sets_event(self):
        screen_overlay.CANCEL.clear()
        screen_overlay.cancel()
        self.assertTrue(screen_overlay.CANCEL.is_set())
        screen_overlay.CANCEL.clear()

    def test_virtual_screen_without_windows_raises_runtime_error(self):
        with patch.object(screen_overlay.ctypes, "windll", types.SimpleNamespace(), create=True):
            with self.assertRaisesRegex(RuntimeError, "Bildschirmgröße"):
                screen_overlay.virtual_screen()


if __name__ == "__main__":
    unittest.main(verbosity=2)
