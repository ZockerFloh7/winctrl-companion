"""Notifications from the worker process: native Windows toasts and styled popups."""
import base64
import html
import math
import subprocess
import sys

POPUP_POSITIONS = ("top_right", "top_left", "bottom_right", "bottom_left", "center")
POPUP_STYLES = {
    "dark": {"bg": "#1e293b", "border": "#334155", "title": "#f8fafc", "text": "#cbd5e1",
             "accent": "#38bdf8", "close": "#94a3b8", "hover": "#334155"},
    "light": {"bg": "#ffffff", "border": "#cbd5e1", "title": "#0f172a", "text": "#475569",
              "accent": "#0284c7", "close": "#64748b", "hover": "#e2e8f0"},
    "blue": {"bg": "#075985", "border": "#0ea5e9", "title": "#ffffff", "text": "#e0f2fe",
             "accent": "#38bdf8", "close": "#bae6fd", "hover": "#0369a1"},
}
POPUP_DEFAULT_SIZE = "380,120"
POPUP_MARGIN = 24
POPUP_MIN_WIDTH, POPUP_MAX_WIDTH = 160, 1600
POPUP_MIN_HEIGHT, POPUP_MAX_HEIGHT = 70, 1000
POPUP_MIN_DURATION, POPUP_MAX_DURATION = 1, 600


def _script(title, message):
    safe_title = html.escape(str(title), quote=True)
    safe_message = html.escape(str(message), quote=True)
    return (
        "$ErrorActionPreference = 'Stop'\n"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null\n"
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument\n"
        "$xml.LoadXml('<toast><visual><binding template=\\\"ToastGeneric\\\">"
        f"<text>{safe_title}</text><text>{safe_message}</text>"
        "</binding></visual></toast>')\n"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)\n"
        "$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\\\WindowsPowerShell\\\\v1.0\\\\powershell.exe'\n"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)\n"
    )


def toast(title, message, timeout=15):
    """Show a Windows toast notification; raises RuntimeError when PowerShell fails."""
    script = _script(title, message)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    command = ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    options = {}
    if sys.platform == "win32":
        try:
            from executor import hidden_process_options

            options = hidden_process_options()
        except Exception:
            options = {}
    try:
        subprocess.run(command, check=True, timeout=timeout, **options)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Windows-Benachrichtigung fehlgeschlagen: " + str(error)) from error


def parse_popup_size(text):
    """Parse 'Breite,Höhe' in pixels and check the allowed range."""
    parts = str(text).strip().split(",")
    if len(parts) != 2:
        raise ValueError("Popup-Größe muss Breite,Höhe sein, z. B. 380,120.")
    try:
        width, height = (int(part.strip()) for part in parts)
    except ValueError as error:
        raise ValueError("Popup-Größe muss Breite,Höhe sein, z. B. 380,120.") from error
    if not (POPUP_MIN_WIDTH <= width <= POPUP_MAX_WIDTH and POPUP_MIN_HEIGHT <= height <= POPUP_MAX_HEIGHT):
        raise ValueError(
            f"Popup-Größe muss zwischen {POPUP_MIN_WIDTH} und {POPUP_MAX_WIDTH} px breit "
            f"und zwischen {POPUP_MIN_HEIGHT} und {POPUP_MAX_HEIGHT} px hoch sein."
        )
    return width, height


def parse_popup_duration(value):
    """Parse the display duration in seconds (1 to 600)."""
    try:
        duration = float(str(value).replace(",", ".").strip())
    except ValueError as error:
        raise ValueError("Popup-Dauer muss eine Zahl zwischen 1 und 600 Sekunden sein.") from error
    if not math.isfinite(duration) or not POPUP_MIN_DURATION <= duration <= POPUP_MAX_DURATION:
        raise ValueError("Popup-Dauer muss eine Zahl zwischen 1 und 600 Sekunden sein.")
    return duration


def _parse_flag(value, label):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("on", "true", "1", "yes", "an", "ein"):
        return True
    if text in ("off", "false", "0", "no", "aus"):
        return False
    raise ValueError(f"{label} muss An oder Aus sein.")


def parse_popup_options(duration=5, size=POPUP_DEFAULT_SIZE, position="top_right", style="dark",
                        bar=True, center=False, fullscreen=False):
    """Validate the popup settings and return them as a dict."""
    width, height = parse_popup_size(size)
    if position not in POPUP_POSITIONS:
        raise ValueError("Unbekannte Popup-Position.")
    if style not in POPUP_STYLES:
        raise ValueError("Unbekannter Popup-Stil.")
    return {
        "duration": parse_popup_duration(duration),
        "width": width,
        "height": height,
        "position": position,
        "style": style,
        "bar": _parse_flag(bar, "Popup-Balken"),
        "center": _parse_flag(center, "Popup-Text zentrieren"),
        "fullscreen": _parse_flag(fullscreen, "Popup-Vollbild"),
    }


def popup_geometry(width, height, position, area, margin=POPUP_MARGIN):
    """Top-left corner of the popup inside the work area (left, top, right, bottom)."""
    left, top, right, bottom = area
    if position == "top_right":
        x, y = right - width - margin, top + margin
    elif position == "top_left":
        x, y = left + margin, top + margin
    elif position == "bottom_right":
        x, y = right - width - margin, bottom - height - margin
    elif position == "bottom_left":
        x, y = left + margin, bottom - height - margin
    else:
        x, y = left + (right - left - width) // 2, top + (bottom - top - height) // 2
    x = min(max(x, left), max(left, right - width))
    y = min(max(y, top), max(top, bottom - height))
    return int(x), int(y)


def _work_area(root):
    """Windows work area (without taskbar) in primary screen coordinates."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                            ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

            user32 = ctypes.WinDLL("user32")
            rect = RECT()
            user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT,
                                                      ctypes.POINTER(RECT), wintypes.UINT]
            user32.SystemParametersInfoW.restype = wintypes.BOOL
            if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def _display_popup(tk, title, message, options):
    """Create the borderless popup window and keep it open until timeout or close."""
    colors = POPUP_STYLES[options["style"]]
    width, height = options["width"], options["height"]
    root = tk.Tk()
    try:
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=colors["bg"])
        if options["fullscreen"]:
            width, height = root.winfo_screenwidth(), root.winfo_screenheight()
            x, y = 0, 0
        else:
            x, y = popup_geometry(width, height, options["position"], _work_area(root))
        root.geometry(f"{width}x{height}+{x}+{y}")

        closed = {"done": False}

        def close(_event=None):
            if closed["done"]:
                return
            closed["done"] = True
            try:
                root.destroy()
            except Exception:
                pass

        frame = tk.Frame(root, bg=colors["bg"], highlightbackground=colors["border"], highlightthickness=1)
        frame.pack(fill="both", expand=True)
        left_pad = 14
        if options["bar"]:
            bar = tk.Frame(frame, bg=colors["accent"], width=6)
            bar.pack(side="left", fill="y")
            bar.pack_propagate(False)
        else:
            left_pad = 18
        close_btn = tk.Label(frame, text="×", bg=colors["bg"], fg=colors["close"],
                             activebackground=colors["hover"], activeforeground=colors["title"],
                             font=("Segoe UI", 14), cursor="hand2")
        close_btn.place(relx=1.0, x=-10, y=6, anchor="ne")
        close_btn.bind("<Button-1>", close)
        close_btn.bind("<Enter>", lambda _e: close_btn.configure(bg=colors["hover"]))
        close_btn.bind("<Leave>", lambda _e: close_btn.configure(bg=colors["bg"]))

        content = tk.Frame(frame, bg=colors["bg"])
        content.pack(side="left", fill="both", expand=True, padx=(left_pad, 36), pady=12)
        title_label = tk.Label(content, text=str(title), bg=colors["bg"], fg=colors["title"],
                               font=("Segoe UI", 12, "bold"), anchor="w", justify="left")
        title_label.pack(fill="x", anchor="w")
        bar_width = 6 if options["bar"] else 0
        wrap = max(80, width - bar_width - left_pad - 36 - 8)
        text_anchor = "center" if options["center"] else "w"
        text_justify = "center" if options["center"] else "left"
        message_label = tk.Label(content, text=str(message), bg=colors["bg"], fg=colors["text"],
                                 font=("Segoe UI", 10), anchor=text_anchor, justify=text_justify,
                                 wraplength=wrap)
        message_label.pack(fill="x", anchor=text_anchor, pady=(4, 0))

        root.bind("<Escape>", close)
        root.protocol("WM_DELETE_WINDOW", close)
        root.after(int(options["duration"] * 1000), close)
        root.deiconify()
        root.mainloop()
    except Exception:
        try:
            root.destroy()
        except Exception:
            pass
        raise


def popup(title, message, duration=5, size=POPUP_DEFAULT_SIZE, position="top_right", style="dark",
          bar=True, center=False, fullscreen=False):
    """Show a styled popup window and wait until it closes.

    The popup closes after the configured duration, by clicking × or by pressing Esc.
    """
    options = parse_popup_options(duration, size, position, style, bar=bar, center=center, fullscreen=fullscreen)
    try:
        import tkinter as tk
    except ImportError as error:
        raise RuntimeError("Popup nicht verfügbar (tkinter fehlt): " + str(error)) from error
    try:
        _display_popup(tk, title, message, options)
    except Exception as error:
        if isinstance(error, RuntimeError):
            raise
        raise RuntimeError("Popup konnte nicht angezeigt werden: " + str(error)) from error
