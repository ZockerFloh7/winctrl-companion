"""Image recognition: find a saved reference image on the screen and capture new references."""
import os
import time
from pathlib import Path

DEFAULT_CONFIDENCE = 0.9
REFERENCE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp")
REFERENCE_DIR = "images"


def template_path(value):
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Bitte eine Referenzbild-Datei angeben.")
    target = os.path.expandvars(raw)
    if not os.path.isabs(target):
        raise ValueError("Bitte einen vollständigen Pfad zur Referenzbild-Datei angeben: " + target)
    if os.path.splitext(target)[1].lower() not in REFERENCE_EXTENSIONS:
        raise ValueError("Die Referenzbild-Datei muss auf .png, .jpg oder .bmp enden.")
    if not os.path.isfile(target):
        raise ValueError("Referenzbild nicht gefunden: " + target)
    return target


def load_template(value):
    from PIL import Image

    target = template_path(value)
    try:
        with Image.open(target) as image:
            return image.convert("RGB")
    except OSError as error:
        raise ValueError(f"Referenzbild konnte nicht gelesen werden: {target}: {error}") from error


def grab_region(rect):
    from PIL import ImageGrab

    try:
        return ImageGrab.grab(bbox=rect, all_screens=True)
    except OSError as error:
        raise RuntimeError(
            f"Bildschirmaufnahme fehlgeschlagen (PC gesperrt oder keine aktive Sitzung?): {error}"
        ) from error


def grab_screen(screen="all"):
    """Screenshot as (image, (origin_x, origin_y)) in screen pixels."""
    from PIL import ImageGrab

    if screen == "primary":
        try:
            image = ImageGrab.grab(all_screens=False)
        except OSError as error:
            raise RuntimeError(
                f"Bildschirmaufnahme fehlgeschlagen (PC gesperrt oder keine aktive Sitzung?): {error}"
            ) from error
        return image, (0, 0)
    if screen == "all":
        from winctrl_extensions import list_monitors

        monitors = list_monitors()
        origin = (min(r[0] for _, r in monitors), min(r[1] for _, r in monitors)) if monitors else (0, 0)
        try:
            image = ImageGrab.grab(all_screens=True)
        except OSError as error:
            raise RuntimeError(
                f"Bildschirmaufnahme fehlgeschlagen (PC gesperrt oder keine aktive Sitzung?): {error}"
            ) from error
        return image, origin
    if screen == "secondary":
        from winctrl_extensions import list_monitors, secondary_monitor

        rect = secondary_monitor(list_monitors())
        return grab_region(rect), (rect[0], rect[1])
    raise ValueError("Unbekannte Bildschirmauswahl.")


def match_center(haystack, needle, confidence=DEFAULT_CONFIDENCE, offset=(0, 0)):
    """Find needle in haystack; return the center in screen pixels or None."""
    import cv2
    import numpy as np

    hay = cv2.cvtColor(np.array(haystack.convert("RGB")), cv2.COLOR_RGB2BGR)
    tem = cv2.cvtColor(np.array(needle.convert("RGB")), cv2.COLOR_RGB2BGR)
    height, width = tem.shape[:2]
    if height > hay.shape[0] or width > hay.shape[1]:
        return None
    result = cv2.matchTemplate(hay, tem, cv2.TM_CCOEFF_NORMED)
    _, best, _, location = cv2.minMaxLoc(result)
    if best < confidence:
        return None
    return (int(offset[0] + location[0] + width // 2), int(offset[1] + location[1] + height // 2))


def locate(value, screen="all", confidence=DEFAULT_CONFIDENCE):
    """Find the saved reference image on the screen; returns (x, y) center or None."""
    needle = load_template(value)
    haystack, offset = grab_screen(screen)
    return match_center(haystack, needle, confidence, offset)


def save_reference(image, data_dir):
    """Save the reference image as PNG under data_dir/images and return the full path."""
    folder = Path(data_dir) / REFERENCE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = folder / f"vorlage_{stamp}.png"
    counter = 2
    while target.exists():
        target = folder / f"vorlage_{stamp}_{counter}.png"
        counter += 1
    temp = target.with_suffix(".tmp")
    try:
        image.save(temp, format="PNG")
        os.replace(temp, target)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise
    return str(target)


def list_references(data_dir):
    """Saved reference images as [{'name', 'path', 'modified'}], newest first."""
    folder = Path(data_dir) / REFERENCE_DIR
    if not folder.is_dir():
        return []
    found = []
    for path in folder.iterdir():
        if path.is_file() and path.suffix.lower() in REFERENCE_EXTENSIONS:
            found.append((path.stat().st_mtime, path.name, path))
    found.sort(reverse=True)
    return [{"name": path.name, "path": str(path), "modified": modified} for modified, _, path in found]


def reference_file(data_dir, name):
    """Validated path of a saved reference image."""
    clean = str(name or "")
    if not clean or clean != Path(clean).name or Path(clean).suffix.lower() not in REFERENCE_EXTENSIONS:
        raise ValueError("Ungültiger Vorlagenname: " + clean)
    path = Path(data_dir) / REFERENCE_DIR / clean
    if not path.is_file():
        raise ValueError("Vorlage nicht gefunden: " + clean)
    return path


def delete_reference(data_dir, name):
    path = reference_file(data_dir, name)
    path.unlink()


def capture_reference(data_dir, timeout=30.0):
    """Two F8 presses mark top-left and bottom-right corners; save that area and return its path."""
    import wizards

    area = wizards.wait_for_f8_area(timeout)
    left, top, right, bottom = (int(part) for part in area.split(","))
    image = grab_region((left, top, right + 1, bottom + 1))
    return save_reference(image, data_dir)
