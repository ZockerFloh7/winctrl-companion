"""Additional Windows actions. Imported by executor after its original definitions."""
import math
import os
import time

import ocr
import vision

class LoopFlow(Exception):
    def __init__(self, mode):
        self.mode = mode


def process_running(name):
    import psutil
    wanted = str(name).strip().casefold()
    if not wanted:
        raise ValueError("Bitte einen Prozessnamen angeben, zum Beispiel notepad.exe.")
    for proc in psutil.process_iter(["name"], ad_value=None):
        try:
            if (proc.info.get("name") or "").casefold() == wanted:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def monitor_power(on=False):
    """Turn all monitors off or try to turn them on.

    Turning off always works. Turning on with SC_MONITORPOWER (-1) does not work
    on every monitor (e.g. DisplayPort). Mouse or keyboard input always wakes it.
    """
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                           wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    user32.SendMessageTimeoutW.restype = ctypes.c_size_t
    sent = user32.SendMessageTimeoutW(0xFFFF, 0x0112, 0xF170, -1 if on else 2, 0x0002, 2000, ctypes.byref(result))
    if not sent:
        raise RuntimeError("Bildschirm einschalten abgelehnt" if on else "Bildschirm ausschalten abgelehnt")


def windows(title):
    import pyautogui
    if not str(title).strip():
        raise ValueError("Bitte einen Fenstertitel angeben.")
    return pyautogui.getWindowsWithTitle(str(title))


def audio(value=None, mute=None):
    import comtypes
    comtypes.CoInitialize()
    try:
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetSpeakers()
        if device is None:
            raise RuntimeError("Kein Standard-Audioausgabegerät gefunden.")
        volume = device.EndpointVolume
        if value is not None:
            level = float(value)
            if not math.isfinite(level) or not 0 <= level <= 100:
                raise ValueError("Lautstärke muss zwischen 0 und 100 Prozent liegen.")
            volume.SetMasterVolumeLevelScalar(level / 100, None)
        if mute is not None:
            volume.SetMute(bool(mute), None)
    finally:
        comtypes.CoUninitialize()


SCREENSHOT_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".bmp": "BMP"}
SCREENSHOT_CONTENT_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp"}
# Pointer to the newest screenshot in the data folder; read by GET /screenshot/last.
LAST_SCREENSHOT_FILE = "last_screenshot.json"
SCREENSHOT_LAST_PATH = "/screenshot/last"


def replace_with_retry(source, target, attempts=20, delay=0.05):
    """os.replace, retried while another process (e.g. the HTTP server or a
    network share reader) still has the target open, which Windows refuses."""
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)


def remember_screenshot(target, size):
    import json
    from datetime import datetime
    import storage as store
    record = {"path": str(target), "time": datetime.now().astimezone().isoformat(timespec="seconds"),
              "width": size[0], "height": size[1]}
    final = store.DATA / LAST_SCREENSHOT_FILE
    temp = final.with_suffix(".tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    replace_with_retry(temp, final)


def list_monitors():
    """All monitors as (is_primary, (left, top, right, bottom)) in physical pixels."""
    import ctypes
    from ctypes import wintypes
    # Own WinDLL instance, so the argtypes below do not leak into other users of ctypes.windll.
    user32 = ctypes.WinDLL("user32")

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    monitor_enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                           ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), monitor_enum_proc, wintypes.LPARAM]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    found = []

    def collect(handle, _hdc, _rect, _data):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.rcMonitor
            found.append((bool(info.dwFlags & 1), (r.left, r.top, r.right, r.bottom)))  # 1 = MONITORINFOF_PRIMARY
        return True

    # Pillow captures per-monitor DPI aware; the same context here gives the
    # monitor rectangles in the pixel coordinates of the captured image.
    set_context = getattr(user32, "SetThreadDpiAwarenessContext", None)
    previous = None
    if set_context:
        set_context.restype = ctypes.c_void_p
        set_context.argtypes = [ctypes.c_void_p]
        previous = set_context(-3)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE
    try:
        if not user32.EnumDisplayMonitors(None, None, monitor_enum_proc(collect), 0):
            raise RuntimeError("Monitore konnten nicht ermittelt werden.")
    finally:
        if previous:
            set_context(previous)
    return found


def secondary_monitor(monitors):
    """Rectangle of the second monitor: the leftmost one that is not the primary."""
    others = sorted(rect for primary, rect in monitors if not primary)
    if not others:
        raise RuntimeError("Kein zweiter Monitor gefunden.")
    return others[0]


def screenshot(path, screen="all", area=""):
    """Capture the screen into an image file; returns (absolute path, (width, height)).

    screen: "all" (all monitors), "primary" or "secondary" (see secondary_monitor).
    area: optional "links,oben,rechts,unten"; overrides the screen selection.
    "{zeit}" in the path becomes a timestamp. The file is written under a
    temporary name first and then renamed, so a reader polling the file never
    sees a half-written image.
    """
    from PIL import ImageGrab
    raw = str(path).strip()
    if not raw:
        raise ValueError("Bitte einen Dateipfad für den Screenshot angeben.")
    target = os.path.expandvars(raw.replace("{zeit}", time.strftime("%Y%m%d-%H%M%S")))
    if not os.path.isabs(target):
        raise ValueError(f"Bitte einen vollständigen Pfad angeben, zum Beispiel C:\\Screenshots\\bild.png: {target}")
    fmt = SCREENSHOT_FORMATS.get(os.path.splitext(target)[1].lower())
    if not fmt:
        raise ValueError("Der Screenshot-Pfad muss auf .png, .jpg oder .bmp enden.")
    if screen not in ("all", "primary", "secondary"):
        raise ValueError("Unbekannte Bildschirmauswahl.")
    rect = ocr.parse_area(area)
    try:
        if rect is not None:
            image = ImageGrab.grab(bbox=rect, all_screens=True)
        elif screen == "secondary":
            image = ImageGrab.grab(bbox=secondary_monitor(list_monitors()), all_screens=True)
        else:
            image = ImageGrab.grab(all_screens=screen == "all")
    except OSError as error:
        raise RuntimeError(f"Screenshot fehlgeschlagen (PC gesperrt oder keine aktive Sitzung?): {error}") from error
    if fmt == "JPEG":
        image = image.convert("RGB")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = target + ".tmp"
    try:
        image.save(temp, format=fmt, **({"quality": 90} if fmt == "JPEG" else {}))
        replace_with_retry(temp, target)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise
    return target, image.size


def extend_runner(Base):
    class ExtendedRunner(Base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.loop_depth = 0
            self.last_screenshot = ""
            self.last_error = ""

        def image_confidence(self, b):
            try:
                confidence = float(self.field(b, "CONFIDENCE", vision.DEFAULT_CONFIDENCE))
            except (TypeError, ValueError) as error:
                raise ValueError("Konfidenz muss eine Zahl zwischen 0.1 und 1 sein.") from error
            if not math.isfinite(confidence) or not 0.1 <= confidence <= 1:
                raise ValueError("Konfidenz muss eine Zahl zwischen 0.1 und 1 sein.")
            return confidence

        def value(self, b):
            b = self.normalize(b)
            if b and b.get("type") == "winctrl_process_running":
                self.check()
                return process_running(self.field(b, "VALUE"))
            if b and b.get("type") == "winctrl_screenshot_path":
                self.check()
                return self.last_screenshot
            if b and b.get("type") == "winctrl_window_bounds":
                self.check()
                title = self.field(b, "VALUE")
                found = windows(title)
                if not found:
                    raise ValueError(f"Fenster nicht gefunden: {title}")
                window = found[0]
                return f"{window.left},{window.top},{window.width},{window.height}"
            if b and b.get("type") == "winctrl_error_message":
                self.check()
                return self.last_error
            if b and b.get("type") == "winctrl_read_text":
                self.check()
                lang = self.field(b, "LANG", ocr.DEFAULT_LANG)
                return ocr.read_screen_text(self.field(b, "AREA"), self.field(b, "SCREEN", "all"), lang)
            if b and b.get("type") in ("winctrl_image_exists", "winctrl_image_position"):
                self.check()
                screen = self.field(b, "SCREEN", "all")
                point = vision.locate(self.field(b, "IMAGE"), screen, self.image_confidence(b))
                if b["type"] == "winctrl_image_exists":
                    return point is not None
                return f"{point[0]},{point[1]}" if point else ""
            return super().value(b)

        def sequence(self, b):
            while b:
                self.check()
                if not self.disabled(b):
                    try:
                        self.statement(b)
                    except LoopFlow:
                        raise
                    except Exception as exc:
                        if not getattr(exc, "winctrl_context", False):
                            label = b.get("type", "Block")
                            self.emit("ERROR", f"{label}: {exc}")
                            try:
                                exc.winctrl_context = True
                            except Exception:
                                pass
                        raise
                b = b.get("next", {}).get("block")

        def statement(self, b):
            b = self.normalize(b)
            t = b["type"]
            if t == "winctrl_try_catch":
                try:
                    self.sequence(self.child(b, "DO"))
                except LoopFlow:
                    raise
                except Exception as exc:
                    self.last_error = str(exc)
                    self.emit("WARNING", "Fehler abgefangen: " + self.last_error)
                    self.sequence(self.child(b, "CATCH"))
                return
            if t == "winctrl_retry":
                try:
                    attempts = int(self.field(b, "TIMES", 3))
                    delay = float(self.field(b, "SECONDS", 1))
                except (TypeError, ValueError) as error:
                    raise ValueError("Wiederholen braucht ganze Male und Sekunden ab 0.") from error
                if attempts < 1:
                    raise ValueError("Wiederholen braucht mindestens einen Versuch.")
                if not math.isfinite(delay) or delay < 0:
                    raise ValueError("Pause muss eine endliche Zahl ab 0 sein.")
                for attempt in range(1, attempts + 1):
                    self.check()
                    try:
                        self.sequence(self.child(b, "DO"))
                        return
                    except LoopFlow:
                        raise
                    except Exception as exc:
                        self.last_error = str(exc)
                        if attempt >= attempts:
                            raise
                        self.emit("WARNING", f"Versuch {attempt} von {attempts} fehlgeschlagen: {exc}")
                        self.wait(delay)
                return
            if t == "controls_flow_statements":
                if not self.loop_depth:
                    raise ValueError("Schleifenabbruch ist nur innerhalb einer Schleife erlaubt.")
                mode = self.field(b, "FLOW", "BREAK")
                if mode not in ("BREAK", "CONTINUE"):
                    raise ValueError("Ungültige Schleifensteuerung.")
                raise LoopFlow(mode)
            if t == "winctrl_if_process":
                self.check()
                branch = "DO" if process_running(self.field(b, "VALUE")) else "ELSE"
                self.sequence(self.child(b, branch))
                return
            if t in ("controls_repeat_ext", "controls_whileUntil", "winctrl_loop"):
                remaining = max(0, int(self.value(self.child(b, "TIMES")) or 0)) if t == "controls_repeat_ext" else None
                self.loop_depth += 1
                try:
                    while True:
                        self.check()
                        if remaining is not None:
                            if remaining <= 0:
                                break
                            remaining -= 1
                        elif t == "controls_whileUntil":
                            until = self.field(b, "MODE", "WHILE") == "UNTIL"
                            if bool(self.value(self.child(b, "BOOL"))) == until:
                                break
                        try:
                            self.sequence(self.child(b, "DO"))
                        except LoopFlow as flow:
                            if flow.mode == "BREAK":
                                break
                        # Yield without disabling action timeout or Force-Stop.
                        self.wait(0.01)
                finally:
                    self.loop_depth -= 1
                return
            return super().statement(b)

        def perform(self, b):
            self.check()
            b = self.normalize(b)
            t = b["type"]
            value = self.field(b, "VALUE")
            if t == "winctrl_wait_window":
                seconds = float(self.field(b, "SECONDS", 10))
                if not math.isfinite(seconds) or seconds < 0:
                    raise ValueError("Fenster-Wartezeit muss eine endliche Zahl ab 0 sein.")
                end = time.monotonic() + seconds
                while True:
                    self.check()
                    if windows(value):
                        self.emit("INFO", f"Fenster gefunden: {value}")
                        return
                    if time.monotonic() >= end:
                        raise TimeoutError(f"Fenster nicht gefunden nach {seconds:g} Sekunden: {value}")
                    self.wait(min(0.1, max(0, end - time.monotonic())))
            elif t in ("winctrl_close_window", "winctrl_minimize_window", "winctrl_maximize_window", "winctrl_focus_window"):
                found = windows(value)
                if not found:
                    raise ValueError(f"Fenster nicht gefunden: {value}")
                if len(found) > 1:
                    self.emit("WARNING", f"{len(found)} passende Fenster; verwende das erste: {value}")
                window = found[0]
                if t == "winctrl_close_window":
                    window.close()
                elif t == "winctrl_minimize_window":
                    window.minimize()
                elif t == "winctrl_maximize_window":
                    window.maximize()
                else:
                    if window.isMinimized:
                        window.restore()
                    window.activate()
            elif t == "winctrl_screenshot":
                target, (width, height) = screenshot(value, self.field(b, "SCREEN", "all"), self.field(b, "AREA", ""))
                self.last_screenshot = target
                self.emit("INFO", f"Screenshot gespeichert: {target} ({width}x{height})")
                try:
                    remember_screenshot(target, (width, height))
                except Exception as error:
                    self.emit("WARNING", f"Screenshot gespeichert, aber /screenshot/last nicht aktualisiert: {error}")
            elif t == "winctrl_double_click":
                import pyautogui
                pyautogui.doubleClick(interval=0.1)
            elif t == "winctrl_monitor_off":
                mode = str(self.field(b, "VALUE", "off")).strip().lower()
                if mode not in ("on", "off"):
                    raise ValueError("Bildschirm-Auswahl muss Ein oder Aus sein.")
                monitor_power(mode == "on")
                self.emit("INFO", "Bildschirm eingeschaltet" if mode == "on" else "Bildschirm ausgeschaltet")
            elif t == "winctrl_volume":
                audio(value=value)
            elif t == "winctrl_mute":
                audio(mute=str(value) == "on")
            elif t in ("winctrl_media_next", "winctrl_media_previous"):
                import pyautogui
                pyautogui.press("nexttrack" if t.endswith("next") else "prevtrack")
            elif t == "winctrl_wait_image":
                image = self.field(b, "IMAGE")
                seconds = float(self.field(b, "SECONDS", 10))
                if not math.isfinite(seconds) or seconds < 0:
                    raise ValueError("Bild-Wartezeit muss eine endliche Zahl ab 0 sein.")
                screen = self.field(b, "SCREEN", "all")
                confidence = self.image_confidence(b)
                end = time.monotonic() + seconds
                while True:
                    self.check()
                    if vision.locate(image, screen, confidence) is not None:
                        self.emit("INFO", f"Bild gefunden: {image}")
                        return
                    if time.monotonic() >= end:
                        raise TimeoutError(f"Bild nicht gefunden nach {seconds:g} Sekunden: {image}")
                    self.wait(min(0.25, max(0, end - time.monotonic())))
            elif t == "winctrl_click_image":
                from executor import mouse_click
                import pyautogui
                image = self.field(b, "IMAGE")
                screen = self.field(b, "SCREEN", "all")
                point = vision.locate(image, screen, self.image_confidence(b))
                if point is None:
                    raise ValueError("Bild nicht gefunden: " + str(image))
                self.emit("INFO", f"Bild gefunden bei {point[0]},{point[1]}: {image}")
                pyautogui.moveTo(point[0], point[1])
                mouse_click(pyautogui, self.field(b, "BUTTON", "left"))
            elif t == "winctrl_wait_text":
                text = str(value).strip()
                area, screen = self.field(b, "AREA"), self.field(b, "SCREEN", "all")
                lang = self.field(b, "LANG", ocr.DEFAULT_LANG)
                seconds = float(self.field(b, "SECONDS", 10))
                if not math.isfinite(seconds) or seconds < 0:
                    raise ValueError("Text-Wartezeit muss eine endliche Zahl ab 0 sein.")
                end = time.monotonic() + seconds
                while True:
                    self.check()
                    if ocr.locate_text(text, area, screen, lang) is not None:
                        self.emit("INFO", f"Text gefunden: {text}")
                        return
                    if time.monotonic() >= end:
                        raise TimeoutError(f"Text nicht gefunden nach {seconds:g} Sekunden: {text}")
                    self.wait(min(0.5, max(0, end - time.monotonic())))
            elif t == "winctrl_click_text":
                from executor import mouse_click
                import pyautogui
                text = str(value).strip()
                area, screen = self.field(b, "AREA"), self.field(b, "SCREEN", "all")
                lang = self.field(b, "LANG", ocr.DEFAULT_LANG)
                point = ocr.locate_text(text, area, screen, lang)
                if point is None:
                    raise ValueError("Text nicht gefunden: " + text)
                self.emit("INFO", f"Text gefunden bei {point[0]},{point[1]}: {text}")
                pyautogui.moveTo(point[0], point[1])
                mouse_click(pyautogui, self.field(b, "BUTTON", "left"))
            elif t in ("winctrl_move_window", "winctrl_resize_window"):
                from executor import parse_point

                found = windows(value)
                if not found:
                    raise ValueError(f"Fenster nicht gefunden: {value}")
                if len(found) > 1:
                    self.emit("WARNING", f"{len(found)} passende Fenster; verwende das erste: {value}")
                window = found[0]
                if t == "winctrl_move_window":
                    x, y = parse_point(self.field(b, "POS"))
                    window.moveTo(x, y)
                else:
                    width, height = parse_point(self.field(b, "SIZE"))
                    window.resizeTo(width, height)
            elif t == "winctrl_notify":
                import notifications

                kind = str(self.field(b, "TYPE", "windows")).strip().lower()
                title = self.field(b, "TITLE") or "WinCtrl"
                message = str(self.field(b, "MESSAGE")).strip()
                if not message:
                    raise ValueError("Bitte einen Benachrichtigungstext angeben.")
                if kind == "windows":
                    notifications.toast(title, message)
                    self.emit("INFO", f"Benachrichtigung gesendet: {title}")
                elif kind == "popup":
                    notifications.popup(
                        title, message,
                        duration=self.field(b, "DURATION", 5),
                        size=self.field(b, "SIZE", notifications.POPUP_DEFAULT_SIZE),
                        position=self.field(b, "POSITION", "top_right"),
                        style=self.field(b, "STYLE", "dark"),
                        bar=self.field(b, "BAR", "on"),
                        center=self.field(b, "CENTER", "off"),
                        fullscreen=self.field(b, "FULLSCREEN", "off"),
                    )
                    self.emit("INFO", f"Popup angezeigt: {title}")
                else:
                    raise ValueError("Benachrichtigungs-Typ muss Windows oder Popup sein.")
            else:
                return super().perform(b)
    return ExtendedRunner
