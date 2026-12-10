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


_VK_NAMES = {"space": 0x20, "print": 0x2C, "print_screen": 0x2C, "insert": 0x2D, "delete": 0x2E,
             "home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22, "prior": 0x21, "next": 0x22,
             "pause": 0x13, "scroll_lock": 0x91, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27}


def combo_to_win32(combo):
    """'<ctrl>+<alt>+c' -> (modifiers, virtual-key) for RegisterHotKey, or None."""
    mods, vk = 0, None
    for part in (combo or "").lower().split("+"):
        part = part.strip()
        if part in ("<ctrl>", "<ctrl_l>", "<ctrl_r>"):
            mods |= 0x0002
        elif part in ("<alt>", "<alt_l>", "<alt_r>", "<alt_gr>"):
            mods |= 0x0001
        elif part in ("<shift>", "<shift_l>", "<shift_r>"):
            mods |= 0x0004
        elif part in ("<cmd>", "<win>"):
            mods |= 0x0008
        else:
            key = part.strip("<>")
            if len(key) == 1 and key.isalnum():
                vk = ord(key.upper())
            elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
                vk = 0x6F + int(key[1:])
            else:
                vk = _VK_NAMES.get(key)
    return (mods, vk) if vk else None


class HotKey:
    """Global hotkey (works while another app is in front).
    Windows: native RegisterHotKey (reliable with Ctrl/Alt + letter).
    Other systems: pynput. The callback runs on the Tk thread via polling."""

    def __init__(self, root, combo, callback):
        self.root, self.callback = root, callback
        self.listener = None
        self._thread = None
        self._tid = None
        self.fired = False
        self.error = ""
        self.set(combo)
        self._poll()

    def set(self, combo):
        self.stop()
        self.combo = combo
        self.error = ""
        if not combo:
            return
        if sys.platform == "win32":
            self._start_win32(combo)
        else:
            self._start_pynput(combo)

    # --- windows
    def _start_win32(self, combo):
        parsed = combo_to_win32(combo)
        if not parsed:
            self.error = f"ปุ่มลัด {pretty(combo)} ใช้ไม่ได้"
            return
        mods, vk = parsed
        import threading
        ready = threading.Event()

        def loop():
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._tid = kernel32.GetCurrentThreadId()
            ok = user32.RegisterHotKey(None, 1, mods | 0x4000, vk)  # 0x4000 = MOD_NOREPEAT
            if not ok:
                self.error = f"ปุ่มลัด {pretty(combo)} ถูกโปรแกรมอื่นใช้อยู่ ลองเปลี่ยนปุ่มในหน้าตั้งค่า"
                ready.set()
                return
            ready.set()
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    self.fired = True
            user32.UnregisterHotKey(None, 1)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        ready.wait(2)

    # --- others
    def _start_pynput(self, combo):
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
        if self._thread and self._tid:
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT
                self._thread.join(1)
            except Exception:
                pass
        self._thread = self._tid = None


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
