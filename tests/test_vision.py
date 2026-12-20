"""Image recognition: template matching on synthetic images and reference capture."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import vision


def pattern(width, height, seed=1):
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (height, width, 3), dtype=np.uint8), "RGB")


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.haystack = pattern(200, 160)
        self.needle = self.haystack.crop((30, 40, 50, 50))  # 20x10 at (30,40)

    def test_finds_center_with_offset(self):
        self.assertEqual(vision.match_center(self.haystack, self.needle, 0.9), (40, 45))
        self.assertEqual(vision.match_center(self.haystack, self.needle, 0.9, (100, 200)), (140, 245))

    def test_no_match_below_confidence(self):
        other = pattern(20, 10, seed=99)
        self.assertIsNone(vision.match_center(self.haystack, other, 0.9))

    def test_needle_larger_than_screen(self):
        big = pattern(300, 300, seed=5)
        self.assertIsNone(vision.match_center(self.haystack, big, 0.9))


class TemplatePathTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.image = os.path.join(self.dir, "vorlage.png")
        Image.new("RGB", (8, 8), "red").save(self.image)

    def test_valid_path_and_env_placeholder(self):
        self.assertEqual(vision.template_path(self.image), self.image)
        with patch.dict(os.environ, {"WINCTRL_IMG_DIR": self.dir}):
            value = os.path.join("$WINCTRL_IMG_DIR", "vorlage.png")
            self.assertEqual(vision.template_path(value), self.image)

    def test_rejects_bad_paths(self):
        cases = [
            ("", "Referenzbild-Datei angeben"),
            ("vorlage.png", "vollständigen Pfad"),
            (os.path.join(self.dir, "vorlage.gif"), r"\.png, \.jpg oder \.bmp"),
            (os.path.join(self.dir, "fehlt.png"), "Referenzbild nicht gefunden"),
        ]
        for value, message in cases:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, message):
                    vision.template_path(value)

    def test_unreadable_image(self):
        broken = os.path.join(self.dir, "kaputt.png")
        Path(broken).write_bytes(b"kein bild")
        with self.assertRaisesRegex(ValueError, "konnte nicht gelesen werden"):
            vision.load_template(broken)


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.image = pattern(120, 80)
        self.rect = (1920, 0, 3840, 1080)

    def test_primary(self):
        with patch.object(ImageGrab, "grab", return_value=self.image) as grab:
            image, offset = vision.grab_screen("primary")
        self.assertIs(image, self.image)
        self.assertEqual(offset, (0, 0))
        grab.assert_called_once_with(all_screens=False)

    def test_all_uses_virtual_origin(self):
        monitors = [(False, (-2560, -360, 0, 1080)), (True, (0, 0, 1920, 1080))]
        with patch.object(ImageGrab, "grab", return_value=self.image) as grab, \
                patch("winctrl_extensions.list_monitors", return_value=monitors):
            image, offset = vision.grab_screen("all")
        self.assertIs(image, self.image)
        self.assertEqual(offset, (-2560, -360))
        grab.assert_called_once_with(all_screens=True)

    def test_secondary(self):
        with patch.object(ImageGrab, "grab", return_value=self.image) as grab, \
                patch("winctrl_extensions.list_monitors", return_value=[]), \
                patch("winctrl_extensions.secondary_monitor", return_value=self.rect):
            image, offset = vision.grab_screen("secondary")
        self.assertIs(image, self.image)
        self.assertEqual(offset, (1920, 0))
        grab.assert_called_once_with(bbox=self.rect, all_screens=True)

    def test_unknown_screen(self):
        with self.assertRaisesRegex(ValueError, "Bildschirmauswahl"):
            vision.grab_screen("third")

    def test_grab_failure(self):
        with patch.object(ImageGrab, "grab", side_effect=OSError("gesperrt")):
            with self.assertRaisesRegex(RuntimeError, "PC gesperrt"):
                vision.grab_screen("primary")

    def test_locate_reads_file_and_uses_offset(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        haystack = pattern(200, 160)
        needle = haystack.crop((30, 40, 50, 50))
        path = os.path.join(temp.name, "vorlage.png")
        needle.save(path)
        with patch("vision.grab_screen", return_value=(haystack, (100, 200))) as grab:
            self.assertEqual(vision.locate(path, "all"), (140, 245))
        grab.assert_called_once_with("all")


class ReferenceManagementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.folder = Path(self.dir) / vision.REFERENCE_DIR
        self.folder.mkdir()
        for index, name in enumerate(("alt.png", "neu.png", "bild.bmp")):
            path = self.folder / name
            path.write_bytes(b"x")
            os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
        (self.folder / "notiz.txt").write_text("x", encoding="utf-8")
        (self.folder / "ordner.png").mkdir()

    def test_list_references_newest_first_images_only(self):
        names = [item["name"] for item in vision.list_references(self.dir)]
        self.assertEqual(names, ["bild.bmp", "neu.png", "alt.png"])
        first = vision.list_references(self.dir)[0]
        self.assertEqual(first["path"], str(self.folder / "bild.bmp"))

    def test_list_references_without_folder(self):
        self.assertEqual(vision.list_references(os.path.join(self.dir, "fehlt")), [])

    def test_reference_file_valid_and_invalid(self):
        self.assertEqual(vision.reference_file(self.dir, "neu.png"), self.folder / "neu.png")
        for name in ("", "../neu.png", "ordner/neu.png", "notiz.txt", "fehlt.png", "..", None):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "Ungültiger Vorlagenname|Vorlage nicht gefunden"):
                    vision.reference_file(self.dir, name)

    def test_delete_reference(self):
        vision.delete_reference(self.dir, "alt.png")
        self.assertFalse((self.folder / "alt.png").exists())
        with self.assertRaisesRegex(ValueError, "Vorlage nicht gefunden"):
            vision.delete_reference(self.dir, "alt.png")


class CaptureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.image = Image.new("RGB", (20, 10), "blue")

    def test_capture_saves_png_and_returns_path(self):
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (29, 39)]) as wait, \
                patch("vision.grab_region", return_value=self.image) as grab, \
                patch("vision.time.strftime", return_value="20261220-120000"):
            result = vision.capture_reference(self.dir, timeout=5)
        self.assertEqual(result, os.path.join(self.dir, "images", "vorlage_20261220-120000.png"))
        self.assertTrue(os.path.isfile(result))
        with Image.open(result) as saved:
            self.assertEqual(saved.format, "PNG")
            self.assertEqual(saved.size, (20, 10))
        grab.assert_called_once_with((10, 20, 30, 40))
        self.assertEqual([c.args for c in wait.call_args_list], [(5,), (5,)])

    def test_capture_accepts_reversed_corners(self):
        with patch("wizards.wait_for_f8", side_effect=[(29, 39), (10, 20)]), \
                patch("vision.grab_region", return_value=self.image) as grab, \
                patch("vision.time.strftime", return_value="20261220-120000"):
            vision.capture_reference(self.dir)
        grab.assert_called_once_with((10, 20, 30, 40))

    def test_capture_does_not_overwrite_existing_name(self):
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (29, 39), (10, 20), (29, 39)]), \
                patch("vision.grab_region", return_value=self.image), \
                patch("vision.time.strftime", return_value="20261220-120000"):
            first = vision.capture_reference(self.dir)
            second = vision.capture_reference(self.dir)
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith("vorlage_20261220-120000_2.png"))
        self.assertTrue(os.path.isfile(first))
        self.assertTrue(os.path.isfile(second))

    def test_capture_area_too_small(self):
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (13, 20)]), \
                patch("vision.grab_region") as grab:
            with self.assertRaisesRegex(ValueError, "zu klein"):
                vision.capture_reference(self.dir)
        grab.assert_not_called()
        self.assertFalse((Path(self.dir) / "images").exists())

    def test_capture_timeouts_name_the_corner(self):
        with patch("wizards.wait_for_f8", side_effect=TimeoutError("F8 wurde nicht gedrückt.")):
            with self.assertRaisesRegex(TimeoutError, "Erste Ecke"):
                vision.capture_reference(self.dir)
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), TimeoutError("F8 wurde nicht gedrückt.")]):
            with self.assertRaisesRegex(TimeoutError, "Zweite Ecke"):
                vision.capture_reference(self.dir)

    def test_save_failure_removes_temp_file(self):
        broken = Mock()
        broken.save.side_effect = OSError("Datenträger voll")
        with patch("wizards.wait_for_f8", side_effect=[(10, 20), (29, 39)]), \
                patch("vision.grab_region", return_value=broken), \
                patch("vision.time.strftime", return_value="20261220-120000"):
            with self.assertRaisesRegex(OSError, "Datenträger voll"):
                vision.capture_reference(self.dir)
        images = Path(self.dir) / "images"
        self.assertEqual(list(images.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
