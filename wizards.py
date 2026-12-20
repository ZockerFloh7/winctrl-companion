"""Helpers for the Blockly editor wizards: cursor position, window titles and screen selection."""
import screen_overlay

WaitCancelled = screen_overlay.OverlayCancelled


def cancel_wait():
    """Stop a running screen selection as soon as possible."""
    screen_overlay.cancel()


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


def select_point(timeout=screen_overlay.DEFAULT_TIMEOUT):
    """Open the fullscreen picker and return (x, y) in screen pixels."""
    return screen_overlay.pick_point(timeout=timeout)


def select_region(timeout=screen_overlay.DEFAULT_TIMEOUT):
    """Open the fullscreen picker and return (left, top, right, bottom) in screen pixels."""
    return screen_overlay.select_region(timeout=timeout)


def area_text(timeout=screen_overlay.DEFAULT_TIMEOUT):
    """Drag a rectangle and return it as 'links,oben,rechts,unten'."""
    left, top, right, bottom = select_region(timeout)
    return f"{left},{top},{right},{bottom}"
