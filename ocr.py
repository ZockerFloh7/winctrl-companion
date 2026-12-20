"""OCR with Tesseract: read screen text and find the position of words on the screen."""
import os
import shutil

DEFAULT_LANG = "deu+eng"
LANGUAGES = ("deu+eng", "deu", "eng")


def tesseract_path():
    candidates = []
    configured = os.environ.get("WINCTRL_TESSERACT")
    if configured:
        candidates.append(configured)
    candidates.append(shutil.which("tesseract"))
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    candidates.append(os.path.join(program_files, "Tesseract-OCR", "tesseract.exe"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(os.path.join(local, "Programs", "Tesseract-OCR", "tesseract.exe"))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    raise RuntimeError(
        "Tesseract nicht gefunden. Bitte Tesseract-OCR installieren (Option im Setup) "
        "oder WINCTRL_TESSERACT auf tesseract.exe setzen."
    )


def _engine(lang):
    if lang not in LANGUAGES:
        raise ValueError("Unbekannte OCR-Sprache: " + str(lang))
    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as error:
        raise RuntimeError("pytesseract ist nicht installiert.") from error
    pytesseract.pytesseract.tesseract_cmd = tesseract_path()
    error_type = getattr(pytesseract, "TesseractError", RuntimeError)
    return pytesseract, Output, error_type


def read_text(image, lang=DEFAULT_LANG):
    """Return the recognized text of a PIL image."""
    pytesseract, _, error_type = _engine(lang)
    try:
        return pytesseract.image_to_string(image, lang=lang).strip()
    except error_type as error:
        raise RuntimeError("Tesseract-Fehler: " + str(error)) from error


def find_text(image, text, lang=DEFAULT_LANG):
    """Find a word or phrase in a PIL image; returns its (x, y) center or None."""
    query = str(text or "").strip().casefold()
    if not query:
        raise ValueError("Bitte einen Suchtext angeben.")
    pytesseract, Output, error_type = _engine(lang)
    try:
        data = pytesseract.image_to_data(image, lang=lang, output_type=Output.DICT)
    except error_type as error:
        raise RuntimeError("Tesseract-Fehler: " + str(error)) from error

    lines = {}
    for index, word in enumerate(data.get("text", [])):
        word = str(word).strip()
        if not word:
            continue
        key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
        lines.setdefault(key, []).append(index)

    for key in sorted(lines):
        indexes = lines[key]
        words = [str(data["text"][index]).strip() for index in indexes]
        line_text = " ".join(words).casefold()
        start = line_text.find(query)
        if start < 0:
            continue
        end = start + len(query)
        covered = []
        offset = 0
        for index, word in zip(indexes, words):
            if offset + len(word) > start and offset < end:
                covered.append(index)
            offset += len(word) + 1
        if not covered:
            covered = indexes
        left = min(data["left"][index] for index in covered)
        top = min(data["top"][index] for index in covered)
        right = max(data["left"][index] + data["width"][index] for index in covered)
        bottom = max(data["top"][index] + data["height"][index] for index in covered)
        return (left + right) // 2, (top + bottom) // 2
    return None


def parse_area(value):
    raw = str(value or "").strip()
    if not raw:
        return None
    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("Bereich muss vier Zahlen enthalten: links,oben,rechts,unten.")
    try:
        left, top, right, bottom = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("Bereich muss vier ganze Zahlen enthalten: links,oben,rechts,unten.") from error
    if right <= left or bottom <= top:
        raise ValueError("Bereich ist leer oder ungültig: rechts muss größer als links und unten größer als oben sein.")
    return left, top, right, bottom


def grab_ocr_image(area, screen):
    """Screenshot as (image, (origin_x, origin_y)) for an optional area string."""
    rect = parse_area(area)
    if rect is None:
        from vision import grab_screen

        return grab_screen(screen)
    from vision import grab_region

    return grab_region(rect), (rect[0], rect[1])


def read_screen_text(area, screen, lang=DEFAULT_LANG):
    image, _ = grab_ocr_image(area, screen)
    return read_text(image, lang)


def locate_text(text, area, screen, lang=DEFAULT_LANG):
    image, (offset_x, offset_y) = grab_ocr_image(area, screen)
    point = find_text(image, text, lang)
    if point is None:
        return None
    return offset_x + point[0], offset_y + point[1]
