"""Helpers for the Blockly editor wizards: cursor position and open window titles."""
import ctypes
import threading
import time

VK_F8 = 0x77
POLL_SECONDS = 0.02
CANCEL = threading.Event()


class WaitCancelled(Exception):
    """Raised when the user cancels waiting for F8."""


def cancel_wait():
    """Stop a running wait_for_f8 call as soon as possible."""
    CANCEL.set()


def pointer_position():
    """Current mouse cursor position as (x, y) in screen pixels."""
    import pyautogui

    point = pyautogui.position()
    return int(point.x), int(point.y)


def window_titles():
    """Titles of all open windows, empty ones removed, duplicates removed, sorted."""
    import pyautogui

    titles = []
    for title in pyautogui.getAllTitles():
        title = str(title).strip()
        if title and title not in titles:
            titles.append(title)
    return sorted(titles, key=str.casefold)


def wait_for_f8_area(timeout=30.0):
    """Two F8 presses mark top-left and bottom-right corners; returns 'left,top,right,bottom'."""
    try:
        x1, y1 = wait_for_f8(timeout)
    except TimeoutError as error:
        raise TimeoutError("Erste Ecke: F8 wurde nicht gedrückt.") from error
    try:
        x2, y2 = wait_for_f8(timeout)
    except TimeoutError as error:
        raise TimeoutError("Zweite Ecke: F8 wurde nicht gedrückt.") from error
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    if right - left < 4 or bottom - top < 4:
        raise ValueError("Der gewählte Bereich ist zu klein. Bitte zwei verschiedene Ecken wählen.")
    return f"{left},{top},{right},{bottom}"


def wait_for_f8(timeout=15.0, poll=POLL_SECONDS):
    """Wait until F8 is pressed anywhere on the desktop and return the cursor position then."""
    user32 = ctypes.windll.user32
    deadline = time.monotonic() + float(timeout)
    CANCEL.clear()
    # Ignore a key that is still held from an earlier press.
    while time.monotonic() < deadline and user32.GetAsyncKeyState(VK_F8) & 0x8000:
        if CANCEL.is_set():
            raise WaitCancelled("Aufnahme abgebrochen.")
        time.sleep(poll)
    while time.monotonic() < deadline:
        if CANCEL.is_set():
            raise WaitCancelled("Aufnahme abgebrochen.")
        if user32.GetAsyncKeyState(VK_F8) & 0x8000:
            return pointer_position()
        time.sleep(poll)
    raise TimeoutError("F8 wurde nicht gedrückt.")
