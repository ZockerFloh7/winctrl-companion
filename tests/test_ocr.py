"""OCR helpers with a fake pytesseract module and fake screen images; no real Tesseract call."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ocr


class TesseractPathTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.fake = os.path.join(self.dir, "tesseract.exe")
        Path(self.fake).write_text("", encoding="utf-8")

    def test_env_override_has_priority(self):
        with patch.dict(os.environ, {"WINCTRL_TESSERACT": self.fake}), patch("ocr.shutil.which", return_value=None):
            self.assertEqual(ocr.tesseract_path(), self.fake)

    def test_which_result(self):
        with patch.dict(os.environ, {"WINCTRL_TESSERACT": "", "ProgramFiles": self.dir, "LOCALAPPDATA": self.dir}), \
                patch("ocr.shutil.which", return_value=self.fake):
            self.assertEqual(ocr.tesseract_path(), self.fake)

    def test_missing_tesseract(self):
        with patch.dict(os.environ, {"WINCTRL_TESSERACT": "", "ProgramFiles": self.dir, "LOCALAPPDATA": self.dir}), \
                patch("ocr.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Tesseract nicht gefunden"):
                ocr.tesseract_path()


class FakeTesseract(types.ModuleType):
    class TesseractError(Exception):
        pass

    def __init__(self, text="  Hallo Welt \n", data=None):
        super().__init__("pytesseract")
        self.Output = types.SimpleNamespace(DICT="dict")
        self.pytesseract = types.SimpleNamespace(tesseract_cmd="")
        self.image_to_string = Mock(return_value=text)
        self.image_to_data = Mock(return_value=data or ocr_data([], []))


def ocr_data(words, boxes):
    return {
        "text": list(words),
        "block_num": [1] * len(words),
        "par_num": [1] * len(words),
        "line_num": [1] * len(words),
        "left": [box[0] for box in boxes],
        "top": [box[1] for box in boxes],
        "width": [box[2] for box in boxes],
        "height": [box[3] for box in boxes],
    }


class TextTests(unittest.TestCase):
    def setUp(self):
        self.image = object()
        self.fake = FakeTesseract()
        modules = patch.dict(sys.modules, {"pytesseract": self.fake})
        modules.start()
        self.addCleanup(modules.stop)
        path_patch = patch("ocr.tesseract_path", return_value=r"C:\Tesseract\tesseract.exe")
        path_patch.start()
        self.addCleanup(path_patch.stop)

    def test_read_text_strips_result(self):
        self.assertEqual(ocr.read_text(self.image), "Hallo Welt")
        self.assertEqual(self.fake.pytesseract.tesseract_cmd, r"C:\Tesseract\tesseract.exe")
        self.fake.image_to_string.assert_called_once_with(self.image, lang="deu+eng")

    def test_read_text_wraps_tesseract_error(self):
        self.fake.image_to_string.side_effect = self.fake.TesseractError("Failed loading language 'deu'")
        with self.assertRaisesRegex(RuntimeError, "Tesseract-Fehler"):
            ocr.read_text(self.image, "deu")

    def test_unknown_language(self):
        with self.assertRaisesRegex(ValueError, "Unbekannte OCR-Sprache"):
            ocr.read_text(self.image, "fra")
        self.fake.image_to_string.assert_not_called()

    def test_find_text_single_word(self):
        self.fake.image_to_data.return_value = ocr_data(
            ["Abbrechen", "OK", "Hilfe"], [(10, 20, 80, 20), (200, 20, 30, 20), (400, 20, 40, 20)]
        )
        self.assertEqual(ocr.find_text(self.image, "ok", "deu"), (215, 30))
        self.fake.image_to_data.assert_called_once_with(self.image, lang="deu", output_type="dict")

    def test_find_text_phrase_uses_bounding_box_of_words(self):
        self.fake.image_to_data.return_value = ocr_data(
            ["Bitte", "speichern", "nicht"], [(10, 10, 50, 20), (70, 10, 70, 20), (200, 10, 40, 20)]
        )
        self.assertEqual(ocr.find_text(self.image, "bitte speichern"), (75, 20))

    def test_find_text_not_found(self):
        self.fake.image_to_data.return_value = ocr_data(["Hallo"], [(1, 2, 3, 4)])
        self.assertIsNone(ocr.find_text(self.image, "weg"))

    def test_find_text_requires_query(self):
        with self.assertRaisesRegex(ValueError, "Suchtext"):
            ocr.find_text(self.image, "   ")

    def test_find_text_wraps_tesseract_error(self):
        self.fake.image_to_data.side_effect = self.fake.TesseractError("kaputt")
        with self.assertRaisesRegex(RuntimeError, "Tesseract-Fehler"):
            ocr.find_text(self.image, "OK")


class AreaTests(unittest.TestCase):
    def test_parse_area(self):
        self.assertIsNone(ocr.parse_area(""))
        self.assertIsNone(ocr.parse_area("  "))
        self.assertEqual(ocr.parse_area(" 10, 20, 300, 400 "), (10, 20, 300, 400))

    def test_parse_area_rejects_bad_values(self):
        cases = [("10,20,30", "vier Zahlen"), ("a,b,c,d", "ganze Zahlen"),
                 ("10,10,10,40", "rechts muss größer"), ("10,40,30,40", "unten größer")]
        for value, message in cases:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, message):
                    ocr.parse_area(value)

    def test_grab_without_area_uses_screen(self):
        image = object()
        with patch("vision.grab_screen", return_value=(image, (5, 6))) as grab:
            self.assertEqual(ocr.grab_ocr_image("", "primary"), (image, (5, 6)))
        grab.assert_called_once_with("primary")

    def test_grab_with_area_uses_region_offset(self):
        image = object()
        with patch("vision.grab_region", return_value=image) as grab:
            self.assertEqual(ocr.grab_ocr_image("100,200,300,400", "all"), (image, (100, 200)))
        grab.assert_called_once_with((100, 200, 300, 400))

    def test_read_screen_text(self):
        with patch("ocr.grab_ocr_image", return_value=(object(), (100, 200))) as grab, \
                patch("ocr.read_text", return_value="Text") as read:
            self.assertEqual(ocr.read_screen_text("", "primary", "eng"), "Text")
        grab.assert_called_once_with("", "primary")
        read.assert_called_once()

    def test_locate_text_adds_screen_offset(self):
        with patch("ocr.grab_ocr_image", return_value=(object(), (100, 200))), \
                patch("ocr.find_text", return_value=(5, 6)) as find:
            self.assertEqual(ocr.locate_text("OK", "", "all", "deu"), (105, 206))
        find.assert_called_once()
        with patch("ocr.grab_ocr_image", return_value=(object(), (100, 200))), \
                patch("ocr.find_text", return_value=None):
            self.assertIsNone(ocr.locate_text("OK", "", "all", "deu"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
