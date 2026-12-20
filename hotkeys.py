"""Global Windows hotkeys: parse text like 'ctrl+alt+h' and listen with RegisterHotKey."""
import ctypes
import logging
import threading
import time
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
PM_REMOVE = 1

MODIFIERS = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
MODIFIER_ORDER = ("ctrl", "alt", "shift", "win")
KEYS = {chr(code).lower(): code for code in range(ord("A"), ord("Z") + 1)}
KEYS.update({str(digit): ord(str(digit)) for digit in range(10)})
KEYS.update({f"f{number}": 0x6F + number for number in range(1, 13)})  # VK_F1 = 0x70
KEYS.update({
    "enter": 0x0D, "tab": 0x09, "space": 0x20, "esc": 0x1B, "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
})


def normalize(value):
    """Canonical hotkey text like 'ctrl+alt+h' or '' for empty input."""
    raw = str(value or "").strip().lower()
    if not raw:
        return ""
    parts = [part.strip() for part in raw.split("+")]
    if any(not part for part in parts):
        raise ValueError("Tastenkürzel enthält ein leeres Teil. Beispiel: ctrl+alt+h")
    mods = []
    keys = []
    for part in parts:
        if part in MODIFIERS:
            if part not in mods:
                mods.append(part)
        else:
            keys.append(part)
    if not mods:
        raise ValueError("Tastenkürzel braucht mindestens Ctrl, Alt, Shift oder Win, z.B. ctrl+alt+h.")
    if len(keys) != 1:
        raise ValueError("Tastenkürzel braucht genau eine Taste, z.B. ctrl+alt+h.")
    key = keys[0]
    if key not in KEYS:
        raise ValueError("Unbekannte Taste im Tastenkürzel: " + key)
    ordered = [mod for mod in MODIFIER_ORDER if mod in mods]
    return "+".join(ordered + [key])


def parse(value):
    """Return (modifier bits, virtual key code) for a hotkey text."""
    text = normalize(value)
    if not text:
        raise ValueError("Tastenkürzel darf nicht leer sein.")
    *mods, key = text.split("+")
    bits = 0
    for mod in mods:
        bits |= MODIFIERS[mod]
    return bits, KEYS[key]


class HotkeyListener(threading.Thread):
    """Registers global hotkeys and calls callback(action_id) when one is pressed."""

    def __init__(self, bindings, callback, user32=None, poll=0.05):
        super().__init__(daemon=True)
        self.bindings = list(bindings)
        self.callback = callback
        self.user32 = user32
        self.poll = poll
        self.registered = {}
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        user32 = self.user32
        if user32 is None:
            user32 = ctypes.windll.user32
        try:
            for index, (action_id, text) in enumerate(self.bindings, start=1):
                try:
                    modifiers, vk = parse(text)
                except ValueError as error:
                    logging.warning("Hotkey %r für Aktion %s ungültig: %s", text, action_id, error)
                    continue
                if user32.RegisterHotKey(None, index, modifiers | MOD_NOREPEAT, vk):
                    self.registered[index] = action_id
                else:
                    logging.warning("Hotkey %r ist bereits belegt: %s", text, action_id)
            if not self.registered:
                return
            message = wintypes.MSG()
            while not self._stop_event.is_set():
                if user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_REMOVE):
                    if message.message == WM_HOTKEY and message.wParam in self.registered:
                        action_id = self.registered[message.wParam]
                        try:
                            self.callback(action_id)
                        except Exception:
                            logging.exception("Hotkey-Aktion fehlgeschlagen: %s", action_id)
                else:
                    time.sleep(self.poll)
        finally:
            for hotkey_id in list(self.registered):
                user32.UnregisterHotKey(None, hotkey_id)
            self.registered.clear()
