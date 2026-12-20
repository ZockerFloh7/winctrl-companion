"""Fullscreen selection overlay: drag a rectangle or click a point.

The desktop is shown darker. For an area selection the chosen rectangle stays
bright. A round magnifier follows the cursor. Esc or right click cancels.
"""
import ctypes
import threading
import time

CANCEL = threading.Event()
MIN_SIZE = 4
MAGNIFIER_RADIUS = 20
MAGNIFIER_ZOOM = 4
ACCENT = "#38bdf8"
DEFAULT_TIMEOUT = 120.0
DIM_FACTOR = 0.4

AREA_TEXT = "Rechteck mit gedrückter linker Maustaste aufziehen – Esc oder Rechtsklick bricht ab."
POINT_TEXT = "Maus auf die Zielstelle bewegen und klicken – Esc oder Rechtsklick bricht ab."
TOO_SMALL_TEXT = "Bereich ist zu klein – bitte erneut aufziehen. Esc oder Rechtsklick bricht ab."
CANCELLED_TEXT = "Aufnahme abgebrochen."
TIMEOUT_TEXT = "Zeitüberschreitung bei der Auswahl."


class OverlayCancelled(Exception):
    """Raised when the user cancels the selection."""


def cancel():
    CANCEL.set()


def clamp(value, low, high):
    return max(low, min(high, value))


def _make_dpi_aware():
    """Use real screen pixels for Tk and the screenshot on scaled displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen():
    """(x, y, width, height) of all monitors together in screen pixels."""
    try:
        user32 = ctypes.windll.user32
        left = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
        top = user32.GetSystemMetrics(77)    # SM_YVIRTUALSCREEN
        width = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
        height = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
        if width > 0 and height > 0:
            return int(left), int(top), int(width), int(height)
        width = user32.GetSystemMetrics(0)
        height = user32.GetSystemMetrics(1)
        if width > 0 and height > 0:
            return 0, 0, int(width), int(height)
    except Exception as error:
        raise RuntimeError("Bildschirmgröße konnte nicht ermittelt werden: " + str(error)) from error
    raise RuntimeError("Bildschirmgröße konnte nicht ermittelt werden.")


def rect_from_points(x1, y1, x2, y2, origin_x=0, origin_y=0):
    """Screen rectangle (left, top, right, bottom) from two points in the overlay."""
    left, right = sorted((int(x1), int(x2)))
    top, bottom = sorted((int(y1), int(y2)))
    return origin_x + left, origin_y + top, origin_x + right, origin_y + bottom


def magnifier_crop(image, center_x, center_y, radius=MAGNIFIER_RADIUS, zoom=MAGNIFIER_ZOOM):
    """Round zoomed view around a point of a PIL image, with a cross at the point."""
    from PIL import Image, ImageDraw

    width, height = image.size
    size = 2 * radius * zoom
    cx = clamp(int(round(center_x)), 0, max(0, width - 1))
    cy = clamp(int(round(center_y)), 0, max(0, height - 1))
    left = clamp(cx - radius, 0, max(0, width - 2 * radius))
    top = clamp(cy - radius, 0, max(0, height - 2 * radius))
    box = (left, top, min(width, left + 2 * radius), min(height, top + 2 * radius))
    resample = getattr(getattr(Image, "Resampling", Image), "NEAREST")
    crop = image.crop(box).resize((size, size), resample=resample).convert("RGBA")
    cursor_x = int((cx - left) * zoom + zoom // 2)
    cursor_y = int((cy - top) * zoom + zoom // 2)
    draw = ImageDraw.Draw(crop)
    for color, line_width in (("#0f172a", 3), (ACCENT, 1)):
        draw.line((0, cursor_y, size, cursor_y), fill=color, width=line_width)
        draw.line((cursor_x, 0, cursor_x, size), fill=color, width=line_width)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    crop.putalpha(mask)
    ImageDraw.Draw(crop).ellipse((0, 0, size - 1, size - 1), outline=ACCENT, width=3)
    return crop


class _Overlay:
    def __init__(self, mode, timeout, cancel_event):
        self.mode = mode
        self.deadline = time.monotonic() + float(timeout) if timeout else None
        self.cancel_event = cancel_event
        self.result = None
        self.error = None
        self.start = None
        self.dragging = False
        self.x = 0
        self.y = 0
        self.last_crop = 0.0

    def show(self):
        try:
            import tkinter as tk
            from PIL import ImageEnhance, ImageGrab, ImageTk
        except ImportError as error:
            raise RuntimeError("Bildschirmauswahl nicht verfügbar (tkinter fehlt): " + str(error)) from error

        self.tk = tk
        self.ImageTk = ImageTk
        self.ImageEnhance = ImageEnhance
        _make_dpi_aware()
        self.vx, self.vy, self.vw, self.vh = virtual_screen()
        try:
            shot = ImageGrab.grab(bbox=(self.vx, self.vy, self.vx + self.vw, self.vy + self.vh), all_screens=True)
        except OSError as error:
            raise RuntimeError(
                f"Bildschirmaufnahme fehlgeschlagen (PC gesperrt oder keine aktive Sitzung?): {error}"
            ) from error
        self.shot = shot.convert("RGB")
        try:
            self.root = tk.Tk()
        except Exception as error:
            raise RuntimeError("Bildschirmauswahl konnte nicht geöffnet werden: " + str(error)) from error
        try:
            self._build()
        except BaseException:
            try:
                self.root.destroy()
            except Exception:
                pass
            raise

    def _build(self):
        tk = self.tk
        root = self.root
        root.withdraw()
        root.overrideredirect(True)
        root.geometry(f"{self.vw}x{self.vh}+{self.vx}+{self.vy}")
        root.configure(bg="#000000")
        self.canvas = tk.Canvas(root, width=self.vw, height=self.vh, highlightthickness=0,
                                bd=0, bg="#000000", cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)

        dim = self.ImageEnhance.Brightness(self.shot).enhance(DIM_FACTOR)
        self.dim_photo = self.ImageTk.PhotoImage(dim)
        self.canvas.create_image(0, 0, anchor="nw", image=self.dim_photo)

        self.sel_item = self.canvas.create_image(0, 0, anchor="nw", image=self.dim_photo, state="hidden")
        self.rect_id = self.canvas.create_rectangle(0, 0, 1, 1, outline=ACCENT, width=2, state="hidden")
        self.line_h = self.canvas.create_line(0, 0, self.vw, 0, fill="#f8fafc", width=1, dash=(4, 4), state="hidden")
        self.line_v = self.canvas.create_line(0, 0, 0, self.vh, fill="#f8fafc", width=1, dash=(4, 4), state="hidden")

        size = 2 * MAGNIFIER_RADIUS * MAGNIFIER_ZOOM
        self.mag_item = self.canvas.create_image(0, 0, anchor="nw", state="hidden")
        self.mag_border = self.canvas.create_oval(0, 0, size, size, outline=ACCENT, width=3, state="hidden")

        self.default_text = AREA_TEXT if self.mode == "area" else POINT_TEXT
        self.banner_bg = self.canvas.create_rectangle(0, 0, 1, 1, fill="#0f172a", outline=ACCENT)
        self.banner_text = self.canvas.create_text(20, 26, anchor="nw", text=self.default_text,
                                                   fill="#f8fafc", font=("Segoe UI", 12))
        self._place_banner(self.default_text)

        self.info_bg = self.canvas.create_rectangle(0, 0, 1, 1, fill="#0f172a", outline=ACCENT, state="hidden")
        self.info_text = self.canvas.create_text(0, 0, anchor="nw", text="", fill="#f8fafc",
                                                 font=("Segoe UI", 11), state="hidden")

        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", lambda e: self.finish_error(OverlayCancelled(CANCELLED_TEXT)))
        root.bind("<Escape>", lambda e: self.finish_error(OverlayCancelled(CANCELLED_TEXT)))

        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.focus_force()
        root.after(80, self.check_cancel)

    def _place_banner(self, text):
        self.canvas.itemconfigure(self.banner_text, text=text)
        bbox = self.canvas.bbox(self.banner_text)
        if not bbox:
            return
        width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = max(16, (self.vw - width) // 2)
        ty = 26
        self.canvas.coords(self.banner_text, tx, ty)
        self.canvas.coords(self.banner_bg, tx - 16, ty - 10, min(self.vw - 8, tx + width + 16), ty + height + 10)

    def _draw_cursor(self):
        x, y = self.x, self.y
        self.canvas.coords(self.line_h, 0, y, self.vw, y)
        self.canvas.coords(self.line_v, x, 0, x, self.vh)
        self.canvas.itemconfigure(self.line_h, state="normal")
        self.canvas.itemconfigure(self.line_v, state="normal")

        size = 2 * MAGNIFIER_RADIUS * MAGNIFIER_ZOOM
        margin = 24
        mx = x + margin
        if mx + size > self.vw:
            mx = x - margin - size
        my = y + margin
        if my + size > self.vh:
            my = y - margin - size
        mx = clamp(mx, 0, max(0, self.vw - size))
        my = clamp(my, 0, max(0, self.vh - size))
        try:
            crop = magnifier_crop(self.shot, x, y)
            self.mag_photo = self.ImageTk.PhotoImage(crop)
            self.canvas.coords(self.mag_item, mx, my)
            self.canvas.itemconfigure(self.mag_item, image=self.mag_photo, state="normal")
            self.canvas.coords(self.mag_border, mx, my, mx + size, my + size)
            self.canvas.itemconfigure(self.mag_border, state="normal")
        except Exception:
            pass

        if self.mode == "area" and self.dragging and self.start:
            sx, sy = self.start
            left, right = sorted((sx, x))
            top, bottom = sorted((sy, y))
            label = f"{self.vx + left},{self.vy + top}  {right - left}×{bottom - top}"
        else:
            label = f"X={self.vx + x}  Y={self.vy + y}"
        self.canvas.itemconfigure(self.info_text, text=label, state="normal")
        self.canvas.itemconfigure(self.info_bg, state="normal")
        bbox = self.canvas.bbox(self.info_text)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ix = clamp(x + 18, 8, max(8, self.vw - tw - 16))
        iy = y + 20
        if iy + th + 12 > self.vh:
            iy = y - th - 20
        self.canvas.coords(self.info_text, ix, iy)
        self.canvas.coords(self.info_bg, ix - 8, iy - 4, ix + tw + 8, iy + th + 4)

    def _update_selection(self, x2, y2):
        if not self.start:
            return
        x1, y1 = self.start
        left, right = sorted((x1, x2))
        top, bottom = sorted((y1, y2))
        if right - left < 1:
            right = left + 1
        if bottom - top < 1:
            bottom = top + 1
        self.canvas.coords(self.rect_id, left, top, right, bottom)
        self.canvas.itemconfigure(self.rect_id, state="normal")
        box = (clamp(left, 0, self.vw), clamp(top, 0, self.vh),
               clamp(right, 0, self.vw), clamp(bottom, 0, self.vh))
        now = time.monotonic()
        if box[2] > box[0] and box[3] > box[1] and now - self.last_crop >= 0.03:
            self.last_crop = now
            try:
                crop = self.shot.crop(box)
                self.sel_photo = self.ImageTk.PhotoImage(crop)
                self.canvas.coords(self.sel_item, box[0], box[1])
                self.canvas.itemconfigure(self.sel_item, image=self.sel_photo, state="normal")
            except Exception:
                pass

    def on_motion(self, event):
        self.x, self.y = event.x, event.y
        if self.dragging and self.mode == "area":
            self._update_selection(event.x, event.y)
        self._draw_cursor()

    def on_press(self, event):
        if self.mode == "point":
            self.finish_result((self.vx + event.x, self.vy + event.y))
            return
        self.x, self.y = event.x, event.y
        self.start = (event.x, event.y)
        self.dragging = True
        self.last_crop = 0.0
        self._place_banner(self.default_text)
        self._update_selection(event.x, event.y)
        self._draw_cursor()

    def on_drag(self, event):
        if not self.dragging:
            return
        self.x, self.y = event.x, event.y
        self._update_selection(event.x, event.y)
        self._draw_cursor()

    def on_release(self, event):
        if not self.dragging or self.mode != "area":
            return
        self.dragging = False
        self.x, self.y = event.x, event.y
        rect = rect_from_points(*self.start, event.x, event.y, self.vx, self.vy)
        left, top, right, bottom = rect
        if right - left < MIN_SIZE or bottom - top < MIN_SIZE:
            self.start = None
            self.canvas.itemconfigure(self.rect_id, state="hidden")
            self.canvas.itemconfigure(self.sel_item, state="hidden")
            self._place_banner(TOO_SMALL_TEXT)
            self._draw_cursor()
            return
        self.finish_result(rect)

    def finish_result(self, value):
        self.result = value
        self.close()

    def finish_error(self, error):
        if self.error is None:
            self.error = error
        self.close()

    def close(self):
        try:
            self.root.quit()
        except Exception:
            pass

    def check_cancel(self):
        if self.result is not None or self.error is not None:
            return
        if self.cancel_event.is_set():
            self.finish_error(OverlayCancelled(CANCELLED_TEXT))
            return
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.finish_error(TimeoutError(TIMEOUT_TEXT))
            return
        try:
            self.root.attributes("-topmost", True)
        except Exception:
            pass
        self.root.after(80, self.check_cancel)


def _run(mode, timeout, cancel_event=None):
    CANCEL.clear()
    overlay = _Overlay(mode, timeout, cancel_event or CANCEL)
    overlay.show()
    try:
        overlay.root.mainloop()
    except Exception as error:
        raise RuntimeError("Bildschirmauswahl fehlgeschlagen: " + str(error)) from error
    finally:
        try:
            overlay.root.destroy()
        except Exception:
            pass
    if overlay.error is not None:
        raise overlay.error
    return overlay.result


def select_region(timeout=DEFAULT_TIMEOUT):
    """Let the user drag a rectangle. Returns (left, top, right, bottom) in screen pixels."""
    return _run("area", timeout)


def pick_point(timeout=DEFAULT_TIMEOUT):
    """Let the user click a point. Returns (x, y) in screen pixels."""
    return _run("point", timeout)
