"""Snipping-tool style region capture + global hotkey."""
import sys
import tkinter as tk


def enable_dpi_awareness():
    """Make screen coordinates real pixels on Windows (must run before Tk starts)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def grab_all_screens():
    """Screenshot of every monitor as one PIL image + its virtual-desktop origin."""
    import mss
    from PIL import Image
    with mss.mss() as sct:
        mon = sct.monitors[0]  # union of all monitors
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return img, mon["left"], mon["top"]


class SnipOverlay:
    """Full-screen dimmed overlay; drag to select a region. Calls on_done(PIL image)
    with the crop, or on_done(None) if cancelled (Esc / right click / tiny box)."""

    def __init__(self, root, on_done, accent="#00DCD2"):
        from PIL import ImageEnhance, ImageTk
        self.root, self.on_done, self.accent = root, on_done, accent
        self.img, left, top = grab_all_screens()
        w, h = self.img.size
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.geometry(f"{w}x{h}+{left}+{top}")
        self.win.configure(cursor="crosshair")
        self.cv = tk.Canvas(self.win, highlightthickness=0, bd=0, bg="black")
        self.cv.pack(fill="both", expand=True)
        self.win.update_idletasks()
        # the window may be scaled by Windows; map canvas pixels back to screenshot pixels
        cw, ch = max(1, self.win.winfo_width()), max(1, self.win.winfo_height())
        self.sx, self.sy = w / cw, h / ch
        view = self.img if (cw, ch) == (w, h) else self.img.resize((cw, ch))
        self._dim = ImageTk.PhotoImage(ImageEnhance.Brightness(view).enhance(0.45))
        self.view = view
        self.cv.create_image(0, 0, image=self._dim, anchor="nw")
        self.cv.create_text(cw // 2, 40, text="ลากให้ครอบ แถบ URL + รูปปกไลฟ์ + กล่อง Concurrent viewers  •  Esc = ยกเลิก",
                            fill="white", font=("Tahoma", 16, "bold"))
        self.start = None
        self.rect = self.lit = None
        self.cv.bind("<ButtonPress-1>", self._down)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", self._up)
        self.cv.bind("<Button-3>", lambda e: self._finish(None))
        self.win.bind("<Escape>", lambda e: self._finish(None))
        self.win.focus_force()
        self.win.grab_set()

    def _down(self, e):
        self.start = (e.x, e.y)

    def _move(self, e):
        if not self.start:
            return
        x0, y0 = self.start
        x1, y1 = e.x, e.y
        l, t, r, b = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        from PIL import ImageTk
        for item in (self.rect, self.lit):
            if item:
                self.cv.delete(item)
        self.lit = None
        if r - l > 1 and b - t > 1:
            self._crop_tk = ImageTk.PhotoImage(self.view.crop((l, t, r, b)))
            self.lit = self.cv.create_image(l, t, image=self._crop_tk, anchor="nw")
        self.rect = self.cv.create_rectangle(l, t, r, b, outline=self.accent, width=2)
        self.cv.delete("size")
        self.cv.create_text(l + 4, max(12, t - 12), anchor="w", tags="size",
                            text=f"{int((r - l) * self.sx)} × {int((b - t) * self.sy)}",
                            fill=self.accent, font=("Consolas", 11, "bold"))

    def _up(self, e):
        if not self.start:
            return self._finish(None)
        x0, y0 = self.start
        l, t, r, b = min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y)
        if r - l < 20 or b - t < 20:
            return self._finish(None)
        box = (int(l * self.sx), int(t * self.sy), int(r * self.sx), int(b * self.sy))
        self._finish(self.img.crop(box))

    def _finish(self, img):
        try:
            self.win.grab_release()
            self.win.destroy()
        except Exception:
            pass
        self.on_done(img)


class HotKey:
    """Global hotkey (works while another app is in front). The callback is passed
    back to the Tk thread by polling, because Tk is not thread-safe."""

    def __init__(self, root, combo, callback):
        self.root, self.callback = root, callback
        self.listener = None
        self.fired = False
        self.set(combo)
        self._poll()

    def set(self, combo):
        self.stop()
        self.combo = combo
        if not combo:
            return
        try:
            from pynput import keyboard
            self.listener = keyboard.GlobalHotKeys({combo: self._fire})
            self.listener.daemon = True
            self.listener.start()
        except Exception as e:  # bad combo or no display
            self.listener = None
            self.error = str(e)

    def _fire(self):
        self.fired = True

    def _poll(self):
        if self.fired:
            self.fired = False
            self.callback()
        self.root.after(80, self._poll)

    def stop(self):
        if self.listener:
            try:
                self.listener.stop()
            except Exception:
                pass
            self.listener = None


# ---- helpers to turn a Tk key event into pynput's "<ctrl>+<alt>+c" format
_MODS = (("<ctrl>", 0x0004), ("<alt>", 0x20000 if sys.platform == "win32" else 0x0008),
         ("<shift>", 0x0001))
_SKIP = {"Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
         "Meta_L", "Meta_R", "Super_L", "Super_R", "Win_L", "Win_R"}


def combo_from_event(e):
    if e.keysym in _SKIP:
        return None
    mods = [name for name, bit in _MODS if e.state & bit]
    key = e.keysym.lower()
    if len(key) > 1:
        key = f"<{key}>"  # f1..f12, print, etc.
    if not mods and not key.startswith("<f"):
        return None  # require a modifier unless it's a function key
    return "+".join(mods + [key])


def pretty(combo):
    return "+".join(p.strip("<>").capitalize() if len(p) > 1 else p.upper()
                    for p in (combo or "").split("+")) or "—"
