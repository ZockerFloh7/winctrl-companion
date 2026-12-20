"""Helpers for the Blockly editor wizards: cursor position and open window titles."""
import ctypes
import time

VK_F8 = 0x77
POLL_SECONDS = 0.02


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


def wait_for_f8(timeout=15.0, poll=POLL_SECONDS):
    """Wait until F8 is pressed anywhere on the desktop and return the cursor position then."""
    user32 = ctypes.windll.user32
    deadline = time.monotonic() + float(timeout)
    # Ignore a key that is still held from an earlier press.
    while time.monotonic() < deadline and user32.GetAsyncKeyState(VK_F8) & 0x8000:
        time.sleep(poll)
    while time.monotonic() < deadline:
        if user32.GetAsyncKeyState(VK_F8) & 0x8000:
            return pointer_position()
        time.sleep(poll)
    raise TimeoutError("F8 wurde nicht gedrückt.")
