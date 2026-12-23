"""MrSmitety CCV Calculator — pick the best set of lives for the
Once Human Creator Program livestream reward (Gold, Monthly Regular Task).

1. Choose the folder that holds the YouTube Studio "Video insights" screenshots
2. Press "สแกนภาพ" — the program reads length / Peak / Average from each image
3. Fix any value by double-clicking it, click ✓ to drop a live from the count
4. Press "คำนวณ" — it tries every combination and shows the best ones
"""
import itertools
import json
import os
import sys
import traceback


def _fatal(exc_type, exc, tb):
    """pythonw has no console: write the error to a log and show it in a message box."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    log = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "MrSmitetyCCV", "crash.log")
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass
    msg = f"CCV Calculator เปิดไม่ได้\n\n{exc_type.__name__}: {exc}\n\nรายละเอียดอยู่ที่\n{log}"
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "CCV Calculator", 0x10)
    except Exception:
        sys.__stderr__ and sys.__stderr__.write(text)


sys.excepthook = _fatal
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccv_core as core  # noqa: E402
import dialogs  # noqa: E402
import snip  # noqa: E402
import updater  # noqa: E402

APP_TITLE = "MrSmitety CCV Calculator"
CHECK_TASK = "OH CCV Calculator - check"
INSTANCE_PORT = 47341
SETTINGS = Path(os.environ.get("APPDATA", Path.home())) / "MrSmitetyCCV" / "settings.json"
CACHE_NAME = "ccv_data.json"  # saved inside the screenshot folder
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

from theme import *  # noqa: E402,F401,F403


def today_pt():
    try:
        from zoneinfo import ZoneInfo
        import datetime as _dt
        return _dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    except Exception:
        import datetime as _dt
        return _dt.date.today()


def in_submit_window(end, days=6):
    """ฟอร์มของรอบเปิดไม่กี่วันหลังรอบจบ (11-15 เวลา PT) — ไม่ย้อนไปทำรอบเก่า"""
    return 0 < (today_pt() - end).days <= days


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(d):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=3, border_width=1,
                        border_color=LINE, **kw)


def chip(parent, text, fg, color=BG, size=12):
    return ctk.CTkLabel(parent, text=text, fg_color=fg, text_color=color,
                        corner_radius=2, font=F(size, "bold"), padx=6, height=22)


class App(ctk.CTk):
    COLS = ("use", "no", "file", "link", "dur", "peak", "avg", "note")
    HEAD = {"use": "ใช้", "no": "#", "file": "ไฟล์ภาพ", "vid": "Video ID", "link": "ลิงก์ไลฟ์",
            "dur": "ความยาว", "peak": "Peak", "avg": "Average", "note": "สถานะ"}
    WIDTH = {"use": 40, "no": 32, "file": 120, "vid": 105, "link": 225, "dur": 80,
             "peak": 56, "avg": 70, "note": 110}
    EDITABLE = {"dur", "peak", "avg", "link"}
    METHODS = {"เฉลี่ยรายไลฟ์ (ตามฟอร์ม)": "simple", "ถ่วงตามชั่วโมง": "weighted"}
    DEFAULT_HOTKEY = "<ctrl>+<alt>+c"

    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.title(APP_TITLE)
        install_edit_shortcuts(self)
        self._set_icon()
        self.geometry("1360x860")
        self.minsize(1120, 700)

        self.settings = load_settings()
        self.records = []
        self.drive_info = {}
        self._drive = None
        self._busy_drive = False
        self._drive_full = None
        self._yt = None
        self._auto_busy = False
        self._full = None  # (start, end, folder) while Full Auto works on a round
        self._told, self._again_at, self.check_mode = None, 0, False
        self.form_answers = None
        self._bridge = None
        if core.load_rules(self.settings.get("rules_file")) is None:
            core.load_rules()
        self._keep_rules_in_appdata()

        rk, rg = core.ranks(), core.regions()
        self.rank = tk.StringVar(value=self.settings.get("rank") if self.settings.get("rank") in rk else rk[-1])
        self.region = tk.StringVar(value=self.settings.get("region") if self.settings.get("region") in rg else rg[0])
        self._style_tree()
        self._build_header()
        self._build_controls()
        self._build_body()
        if self.settings.get("folder") and Path(self.settings["folder"]).is_dir():
            self.load_cache()
        self._empty_results()
        self._update_drive_lbl()
        self.hotkey = snip.HotKey(self, self.settings.get("hotkey", self.DEFAULT_HOTKEY), self.capture)
        self._update_cap_btn()
        if self.hotkey.error:
            self.status.set(self.hotkey.error)
        threading.Thread(target=updater.clean_old_temp, args=("assets/ccv.ico",), daemon=True).start()
        if self.settings.get("check_updates", True):
            self.after(1500, self.check_updates)
        self.after(8000, self._auto_tick)
        if not self.settings.get("setup_done") and not self.settings.get("folder"):
            self.after(700, self.open_wizard)  # first run: walk the new user through setup
        if self.startup_enabled():
            self.set_startup(True)  # point "start with Windows" at this copy (.exe or script)

    def report_callback_exception(self, exc_type, exc, tb):
        """Errors inside button handlers: log + show instead of failing silently."""
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            log = SETTINGS.parent / "crash.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass
        messagebox.showerror(APP_TITLE, f"เกิดข้อผิดพลาด\n{exc_type.__name__}: {exc}\n\n(บันทึกไว้ใน crash.log)")

    def _keep_rules_in_appdata(self):
        """Copy the rates file into AppData once, so it survives moving to the .exe
        or to another folder (settings, logins and tokens already live there)."""
        try:
            dst = core.user_rules_path()
            if core.CFG_PATH and core.has_rates() and Path(core.CFG_PATH).resolve() != dst.resolve():
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(Path(core.CFG_PATH).read_text(encoding="utf-8"), encoding="utf-8")
                core.load_rules(dst)
                self.settings["rules_file"] = str(dst)
                save_settings(self.settings)
        except Exception:
            pass

    def _set_icon(self):
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets"
        try:
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MrSmitety.CCVCalculator")
                ico = str(base / "ccv.ico")
                self.iconbitmap(ico)
                self.after(300, lambda: self.iconbitmap(ico))  # CTk resets its own icon at start
            self._icon = tk.PhotoImage(file=str(base / "ccv_logo_512.png"))
            self.iconphoto(True, self._icon)
        except Exception:
            pass

    # ------------------------------------------------------------ layout
    def _style_tree(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("CCV.Treeview", background=CARD, fieldbackground=CARD,
                     foreground=TEXT, rowheight=34, borderwidth=0,
                     font=(FONT_NAME, 11))
        st.configure("CCV.Treeview.Heading", background=CARD2, foreground=MUTED,
                     relief="flat", borderwidth=0, font=(FONT_NAME, 10, "bold"),
                     padding=(4, 8))
        st.map("CCV.Treeview.Heading", background=[("active", CARD2)])
        st.map("CCV.Treeview", background=[("selected", "#0F3532")],
               foreground=[("selected", TEXT)])
        st.layout("CCV.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def _build_header(self):
        h = tk.Canvas(self, height=74, bg=BG, highlightthickness=0)
        h.pack(fill="x", padx=22, pady=(14, 4))

        def draw(_=None):
            h.delete("all")
            w = h.winfo_width()
            f = (FONT_NAME, 30, "bold")
            h.create_text(6, 12, text="CCV", anchor="nw", font=f, fill=PINK)
            t = h.create_text(2, 8, text="CCV", anchor="nw", font=f, fill=TEAL)
            x = h.bbox(t)[2] + 16
            h.create_text(x, 12, text="CALCULATOR", anchor="nw", font=(FONT_NAME, 13, "bold"), fill=TEXT)
            h.create_text(x, 34, text="Once Human Creator Program  /  เลือกชุดไลฟ์ส่งงานประจำเดือน",
                          anchor="nw", font=(FONT_NAME, 10), fill=MUTED)
            h.create_line(0, 70, w, 70, fill=LINE)
            h.create_rectangle(0, 68, 120, 72, fill=TEAL, outline="")
            h.create_text(w - 2, 14, text="MRSMITETY", anchor="ne", font=(MONO, 12, "bold"), fill=PINK)
            h.create_text(w - 2, 34, text=f"{self.rank.get().upper()} / {self.region.get().split(' ')[0]}",
                          anchor="ne", font=(MONO, 10), fill=MUTED)

        self._draw_header = draw
        h.bind("<Configure>", draw)

    def _build_controls(self):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(4, 10))

        # folder card
        fc = card(row)
        fc.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(fc, text="01  โฟลเดอร์ภาพ", font=F(12, "bold"), text_color=TEAL).pack(anchor="w", padx=16, pady=(12, 4))
        fr = ctk.CTkFrame(fc, fg_color="transparent")
        fr.pack(fill="x", padx=14, pady=(0, 14))
        self.folder = tk.StringVar(value=self.settings.get("folder", ""))
        ctk.CTkEntry(fr, textvariable=self.folder, height=38, corner_radius=3,
                     fg_color=CARD2, border_color=LINE, font=F(13),
                     placeholder_text="เลือกโฟลเดอร์ที่เก็บภาพแคป Video insights").pack(
            side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(fr, text="เลือก…", width=80, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                      font=F(13), command=self.pick_folder).pack(side="left", padx=(0, 8))
        ctk.CTkButton(fr, text="รอบใหม่…", width=90, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=TEAL_D,
                      text_color=TEAL, font=F(13, "bold"), command=self.new_round).pack(side="left", padx=(0, 8))
        self.scan_btn = ctk.CTkButton(fr, text="สแกนภาพ", width=110, height=38, corner_radius=3,
                                      fg_color=PINK, hover_color=PINK_D, font=F(13, "bold"),
                                      command=self.scan)
        self.scan_btn.pack(side="left", padx=(0, 8))
        ctk.CTkButton(fr, text="สแกนใหม่", width=84, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                      font=F(12), command=lambda: self.scan(force=True)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(fr, text="เริ่มเดือนใหม่", width=110, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color="#3A1A26", border_width=1, border_color="#5A2236",
                      text_color="#FFB3C0", font=F(12), command=self.reset_round).pack(side="left", padx=(0, 8))
        ctk.CTkButton(fr, text="ตั้งค่า", width=70, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                      font=F(12), command=lambda: dialogs.SettingsDialog(self)).pack(side="left")


        # rules card (own row)
        row2 = ctk.CTkFrame(self, fg_color="transparent")
        row2.pack(fill="x", padx=22, pady=(0, 10))
        rc = card(row2)
        rc.pack(fill="x")
        ctk.CTkLabel(rc, text="02  เงื่อนไข", font=F(12, "bold"), text_color=TEAL).pack(anchor="w", padx=16, pady=(12, 4))
        rr = ctk.CTkFrame(rc, fg_color="transparent")
        rr.pack(fill="x", padx=14, pady=(0, 14))
        self.rank_btn = ctk.CTkSegmentedButton(rr, values=core.ranks(), variable=self.rank,
                               height=38, corner_radius=3, font=F(12, "bold"),
                               selected_color=PINK, selected_hover_color=PINK_D,
                               unselected_color=CARD2, fg_color=CARD2,
                               command=self._on_rank_region)
        self.rank_btn.pack(side="left", padx=(0, 10))
        self.region_menu = ctk.CTkOptionMenu(rr, variable=self.region, command=self._on_rank_region, values=core.regions(),
                          width=150, height=38, corner_radius=3, fg_color=CARD2,
                          button_color=CARD2, button_hover_color=LINE,
                          dropdown_fg_color=CARD2, font=F(13))
        self.region_menu.pack(side="left", padx=(0, 10))
        inv = {v: k for k, v in self.METHODS.items()}
        self.method_lbl = tk.StringVar(value=inv.get(self.settings.get("method", "simple"), "เฉลี่ยรายไลฟ์ (ตามฟอร์ม)"))
        ctk.CTkSegmentedButton(rr, values=list(self.METHODS), variable=self.method_lbl,
                               height=38, corner_radius=3, font=F(12),
                               selected_color=TEAL_D, selected_hover_color=TEAL_D,
                               unselected_color=CARD2, fg_color=CARD2).pack(side="left", padx=(0, 10))
        r = {**core.default_rules(), **self.settings.get("rules", {})}
        self.min_lives = tk.StringVar(value=str(r["min_lives"]))
        self.min_h = tk.StringVar(value=f"{r['min_hours']:g}")
        self.max_h = tk.StringVar(value=f"{r['max_hours']:g}")
        for label, var in (("ไลฟ์ ≥", self.min_lives), ("ชม. ≥", self.min_h), ("ชม. ≤", self.max_h)):
            ctk.CTkLabel(rr, text=label, font=F(12), text_color=MUTED).pack(side="left", padx=(10, 4))
            ctk.CTkEntry(rr, textvariable=var, width=48, height=38, corner_radius=3,
                         fg_color=CARD2, border_color=LINE, justify="center",
                         font=F(13, "bold")).pack(side="left", padx=(0, 8))
        self.rules_lbl = tk.StringVar()
        ctk.CTkButton(rr, text="ไฟล์เรท…", width=90, height=38, corner_radius=3,
                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                      font=F(12), command=self.pick_rules).pack(side="right")
        ctk.CTkLabel(rr, textvariable=self.rules_lbl, font=F(11), text_color=MUTED).pack(side="right", padx=8)
        self._update_rules_lbl()


    def _update_rules_lbl(self):
        if core.CFG_PATH is None:
            self.rules_lbl.set("ยังไม่มีไฟล์เรท")
        elif not core.has_rates():
            self.rules_lbl.set(f"{core.CFG_PATH.name} (ยังไม่ได้ใส่เรท)")
        else:
            self.rules_lbl.set(f"เรท: {core.CFG_PATH.name}")

    def pick_rules(self):
        f = filedialog.askopenfilename(title="เลือกไฟล์เรท ccv_rules.json",
                                       filetypes=[("JSON", "*.json")])
        if not f:
            return
        if core.load_rules(f) is None:
            messagebox.showerror(APP_TITLE, "อ่านไฟล์เรทไม่ได้ ตรวจรูปแบบไฟล์อีกครั้ง")
            if core.load_rules(self.settings.get("rules_file")) is None:
                core.load_rules()
            return
        # keep a copy in AppData so it is found next time
        try:
            dst = core.user_rules_path()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(Path(f).read_text(encoding="utf-8"), encoding="utf-8")
            core.load_rules(dst)
        except Exception:
            pass
        self.settings["rules_file"] = str(core.CFG_PATH)
        self.reload_rules_ui()

    def reload_rules_ui(self):
        """Refresh rank / region choices and rule fields after the rates file changed."""
        self.rank_btn.configure(values=core.ranks())
        self.region_menu.configure(values=core.regions())
        if self.rank.get() not in core.ranks():
            self.rank.set(core.ranks()[-1])
        if self.region.get() not in core.regions():
            self.region.set(core.regions()[0])
        d = core.default_rules()
        self.min_lives.set(str(d["min_lives"]))
        self.min_h.set(f"{d['min_hours']:g}")
        self.max_h.set(f"{d['max_hours']:g}")
        self._update_rules_lbl()
        self._on_rank_region()

    def _on_rank_region(self, _=None):
        self.remember()
        self._draw_header()
        self._empty_results()

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        body.grid_columnconfigure(0, weight=7, uniform="body")
        body.grid_columnconfigure(1, weight=3, uniform="body")
        body.grid_rowconfigure(0, weight=1)

        # table card
        tc = card(body)
        tc.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        top = ctk.CTkFrame(tc, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(top, text="03  ไลฟ์ในรอบนี้", font=F(13, "bold"), text_color=TEAL).pack(side="left")
        self.count_chip = chip(top, "0 ไลฟ์", CARD2, MUTED)
        self.count_chip.pack(side="left", padx=8)
        self.cap_btn = ctk.CTkButton(top, text="แคปภาพ", width=150, height=32, corner_radius=3,
                                     fg_color=PINK, hover_color=PINK_D, font=F(12, "bold"),
                                     command=lambda: self.capture(from_button=True))
        self.cap_btn.pack(side="right")
        self.auto_btn = ctk.CTkButton(top, text="ดึงไลฟ์อัตโนมัติ", width=130, height=32, corner_radius=3,
                                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=TEAL_D,
                                      text_color=TEAL, font=F(12, "bold"), command=self.run_autopilot)
        self.auto_btn.pack(side="right", padx=(0, 8))

        holder = ctk.CTkFrame(tc, fg_color=CARD, corner_radius=0)
        holder.pack(fill="both", expand=True, padx=10)
        self.tree = ttk.Treeview(holder, columns=self.COLS, show="headings",
                                 style="CCV.Treeview")
        for c in self.COLS:
            self.tree.heading(c, text=self.HEAD[c])
            self.tree.column(c, width=self.WIDTH[c], minwidth=30,
                             anchor="w" if c in ("file", "note", "link") else "center",
                             stretch=c in ("file", "link", "note"))
        sb = ctk.CTkScrollbar(holder, command=self.tree.yview, fg_color=CARD,
                              button_color=LINE)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.tag_configure("odd", background="#15191C")
        self.tree.tag_configure("warn", background="#3A1A26", foreground="#FFB3C0")
        self.tree.tag_configure("off", foreground="#5C6370")
        self.tree.bind("<Button-1>", self.on_click)
        self.tree.bind("<Double-1>", self.on_double)
        self.tree.bind("<Button-3>", self.on_right)

        foot = ctk.CTkFrame(tc, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(8, 14))
        self.progress = ctk.CTkProgressBar(foot, height=4, corner_radius=0,
                                           progress_color=PINK, fg_color=CARD2)
        self.progress.set(0)
        self.progress.pack(fill="x", pady=(0, 8))
        self.status = tk.StringVar(value="เลือกโฟลเดอร์ (หรือ รอบใหม่…) แล้วแคปภาพ / สแกนภาพ  •  ดับเบิลคลิก = แก้ค่า  •  คลิกช่องใช้ = เอาเข้า/ออก")
        ctk.CTkLabel(foot, textvariable=self.status, font=F(12), text_color=MUTED,
                     anchor="w", justify="left", wraplength=640).pack(fill="x")

        # results card
        res = card(body)
        res.grid(row=0, column=1, sticky="nsew")
        rh = ctk.CTkFrame(res, fg_color="transparent")
        rh.pack(fill="x", padx=16, pady=(12, 4))
        ctk.CTkLabel(rh, text="04  ผลลัพธ์", font=F(13, "bold"), text_color=TEAL).pack(side="left")
        ctk.CTkButton(rh, text="คำนวณ", width=110, height=32, corner_radius=3,
                      fg_color=TEAL, hover_color=TEAL_D, text_color=BG,
                      font=F(13, "bold"), command=self.calculate).pack(side="right")

        # steps 05 / 06 pinned at the bottom of the results card
        steps = ctk.CTkFrame(res, fg_color="transparent")
        steps.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        ctk.CTkFrame(steps, height=1, fg_color=LINE).pack(fill="x", pady=(0, 8))
        self.drive_btn = ctk.CTkButton(steps, text="05  อัปขึ้น Drive", height=36, corner_radius=3,
                                       fg_color=CARD2, hover_color=LINE, border_width=1, border_color=PINK,
                                       text_color=TEXT, font=F(12, "bold"), command=self.drive_upload)
        self.drive_btn.pack(fill="x")
        self.drive_lbl = ctk.CTkLabel(steps, text="", font=F(10), text_color=MUTED, anchor="w")
        self.drive_lbl.pack(fill="x", pady=(2, 6))
        self.form_btn = ctk.CTkButton(steps, text="06  กรอกฟอร์ม", height=36, corner_radius=3,
                                      fg_color=CARD2, hover_color=LINE, border_width=1, border_color=TEAL_D,
                                      text_color=TEAL, font=F(12, "bold"), command=self.open_form)
        self.form_btn.pack(fill="x")

        self.res = ctk.CTkScrollableFrame(res, fg_color="transparent",
                                          scrollbar_button_color=LINE)
        self.res.pack(fill="both", expand=True, padx=6, pady=(0, 4))

    # ------------------------------------------------------------ folder / cache
    def pick_folder(self):
        d = filedialog.askdirectory(initialdir=self.folder.get() or None)
        if d:
            self.open_folder(d)

    def open_folder(self, d):
        self.folder.set(str(d))
        self.records, self.drive_info = [], {}
        self._update_drive_lbl()
        self.load_cache()
        self.refresh()
        self._empty_results()
        self.remember()

    # ------------------------------------------------------------ new round / capture
    def new_round(self, ref_date=None):
        cur = Path(self.folder.get()) if self.folder.get() else None
        parent = self.settings.get("rounds_parent") or (str(cur.parent) if cur and cur.is_dir() else
                                                          str(Path.home() / "Documents" / "OH CCV"))

        def created(path):
            self.settings["rounds_parent"] = str(path.parent)
            self.open_folder(path)
            self.status.set(f"สร้างโฟลเดอร์รอบใหม่แล้ว: {path.name}  •  กด {snip.pretty(self.hotkey.combo)} เพื่อแคปภาพ")
        dialogs.RoundDialog(self, parent, created, ref_date)

    def open_wizard(self):
        import wizard
        if getattr(self, "_wizard", None) is not None and self._wizard.winfo_exists():
            self._wizard.lift()
            return
        self._wizard = wizard.SetupWizard(self)

    def reset_round(self):
        """Start a new month: clear the current round from the screen (files on disk stay)."""
        if not messagebox.askyesno(APP_TITLE, "เริ่มเดือนใหม่?\n\n"
                                              "จะล้างตาราง ผลลัพธ์ และลิงก์ Drive / ฟอร์มของรอบที่เปิดอยู่ออกจากหน้าจอ\n"
                                              "และนับว่ารอบนี้ส่งแล้ว (Autopilot จะไม่กลับมาแก้รอบนี้)\n"
                                              "ภาพและข้อมูลของรอบเก่ายังอยู่ในโฟลเดอร์เดิม (เปิดกลับมาดูได้)\n"
                                              "ค่าที่ตั้งไว้ (Discord, ปุ่มลัด, Drive, เรท) ยังอยู่ครบ"):
            return
        old = Path(self.folder.get()) if self.folder.get() else None
        if old:
            per = self.parse_round(old.name)
            if per:  # you are done with this round: Autopilot must not touch it again
                done = self.settings.setdefault("autopilot_done", [])
                if dialogs.round_name(*per) not in done:
                    done.append(dialogs.round_name(*per))
        if old and old.is_dir() and not self.settings.get("rounds_parent"):
            self.settings["rounds_parent"] = str(old.parent)  # new round goes next to the old one
        self.folder.set("")
        self.records, self.drive_info, self.form_answers = [], {}, None
        self.refresh()
        self._empty_results()
        self._update_drive_lbl()
        self.progress.set(0)
        self.remember()
        self.status.set("เริ่มเดือนใหม่ • สร้างโฟลเดอร์ของรอบใหม่เพื่อเริ่มแคปภาพ")
        import datetime as _dt
        # suggest the round that starts after today's (on the 10th that is the next month)
        self.new_round(_dt.date.today() + _dt.timedelta(days=1))

    def set_hotkey(self, combo):
        self.settings["hotkey"] = combo
        self.remember()
        self.hotkey.set(combo)
        self._update_cap_btn()
        if self.hotkey.error:
            messagebox.showwarning(APP_TITLE, self.hotkey.error)

    def _update_cap_btn(self):
        self.cap_btn.configure(text=f"แคปภาพ  {snip.pretty(self.hotkey.combo)}")

    def capture(self, from_button=False):
        if getattr(self, "_snipping", False):
            return
        folder = Path(self.folder.get()) if self.folder.get() else None
        if not folder or not folder.is_dir():
            self.deiconify()
            self.lift()
            if messagebox.askyesno(APP_TITLE, "ยังไม่ได้เลือกโฟลเดอร์ของรอบนี้\nสร้างโฟลเดอร์รอบใหม่เลยไหม?"):
                self.new_round()
            return
        self._snipping = True
        was_visible = self.state() != "iconic"
        if from_button:
            self.iconify()  # get the app out of the way before grabbing the screen
        self.after(350 if from_button else 50, lambda: self._start_snip(folder, from_button or not was_visible))

    def _start_snip(self, folder, restore):
        def done(img):
            self._snipping = False
            if restore:
                self.deiconify()
            if img is None:
                self.status.set("ยกเลิกการแคปภาพ")
                return
            import datetime as _dt
            name = f"live_{_dt.datetime.now():%Y%m%d_%H%M%S}.png"
            path = folder / name
            img.save(path)
            self.status.set(f"บันทึกภาพแล้ว: {name} กำลังอ่านค่า…")
            self.scan(after=self._after_capture)
        try:
            snip.SnipOverlay(self, done, accent=TEAL)
        except Exception as e:
            self._snipping = False
            if restore:
                self.deiconify()
            messagebox.showerror(APP_TITLE, f"แคปหน้าจอไม่ได้: {e}")

    def _after_capture(self):
        if self.settings.get("drive_auto") and self.client_file():
            self.drive_upload(quiet=True)

    # ------------------------------------------------------------ autopilot
    def youtube(self):
        cf = self.client_file()
        if not cf:
            return None
        if self._yt is None:
            import ytapi
            self._yt = ytapi.YouTube(cf, SETTINGS.parent / "yt_token.json")
        return self._yt

    def studio(self):
        import studio_capture
        return studio_capture.StudioBrowser(SETTINGS.parent / "browser",
                                            self.settings.get("studio_browser", "brave"),
                                            wait=20 * 60 if self._auto_busy or self._full else 0)

    def studio_login(self):
        def work():
            try:
                self.studio().login(lambda m: self.after(0, self.status.set, m))
                self.after(0, self.status.set, "ปิดเบราว์เซอร์แล้ว • ถ้าล็อกอิน YouTube เรียบร้อย กด ดึงไลฟ์อัตโนมัติ ได้เลย")
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: messagebox.showerror(APP_TITLE, f"เปิดเบราว์เซอร์ไม่ได้\n{msg}"))
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def parse_round(name, today=None):
        """'11 Nov 2026 - 10 Dec 2026' or '11 Nov - 10 Dec' -> (start, end) dates."""
        import datetime as _dt
        import re as _re
        m = _re.search(r"(\d{1,2})\s*([A-Za-z]{3})[a-z]*\.?\s*(\d{4})?\s*[-–]\s*(\d{1,2})\s*([A-Za-z]{3})[a-z]*\.?\s*(\d{4})?",
                       name or "")
        if not m:
            return None
        mons = [x.lower() for x in dialogs.MONTHS]
        try:
            d1, m1, y1, d2, m2, y2 = (int(m.group(1)), mons.index(m.group(2).lower()) + 1, m.group(3),
                                      int(m.group(4)), mons.index(m.group(5).lower()) + 1, m.group(6))
        except ValueError:
            return None
        t = today or _dt.date.today()
        if not y2:  # no year written: pick the year that puts the end date closest to today
            cands = []
            for yy in (t.year - 1, t.year, t.year + 1):
                try:
                    cands.append((abs((_dt.date(yy, m2, d2) - t).days), yy))
                except ValueError:
                    pass
            y2 = min(cands)[1] if cands else t.year
        y2 = int(y2)
        y1 = int(y1) if y1 else (y2 if m1 <= m2 else y2 - 1)
        try:
            return _dt.date(y1, m1, d1), _dt.date(y2, m2, d2)
        except ValueError:
            return None

    @staticmethod
    def last_completed_period():
        import datetime as _dt
        try:
            from zoneinfo import ZoneInfo
            today = _dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
        except Exception:
            today = _dt.date.today()
        cur_start, _ = dialogs.current_period(today)
        return dialogs.current_period(cur_start - _dt.timedelta(days=1))

    def run_autopilot(self, auto=False, on_done=None):
        """API → screenshots → calculate (→ Drive + form link when auto)."""
        if self._auto_busy:
            return
        folder = Path(self.folder.get()) if self.folder.get() else None
        if not folder or not folder.is_dir():
            if not auto:
                messagebox.showinfo(APP_TITLE, "สร้างหรือเลือกโฟลเดอร์ของรอบก่อนครับ")
            return
        period = self.parse_round(folder.name) or self.last_completed_period()
        y = self.youtube()
        if y is None:
            if not auto:
                messagebox.showinfo(APP_TITLE, "ต้องตั้งค่า client_secret.json และล็อกอิน YouTube API ก่อน\n(หน้าตั้งค่า → YouTube)")
                dialogs.SettingsDialog(self)
            return
        self._auto_busy = True
        self.auto_btn.configure(state="disabled", text="กำลังทำงาน…")
        s, e = period
        say = lambda m: self.after(0, self.status.set, m)

        def work():
            import studio_capture
            try:
                say(f"ดึงรายชื่อไลฟ์ {dialogs.round_name(s, e)} จาก YouTube…")
                lives = y.completed_lives(s, e)
                if not lives:
                    raise RuntimeError("ไม่พบไลฟ์ที่จบแล้วในช่วงนี้")
                stats = y.concurrent([l["video_id"] for l in lives], s)
                names = {l["video_id"]: f"live_{l['video_id']}.png" for l in lives}
                kw = self.settings.get("game_keywords", core.DEFAULT_GAME_KEYWORDS)
                other = set()
                if self.settings.get("game_filter", True):
                    say("เช็ค Game title ของไลฟ์…")
                    games = core.yt_game_titles([l["video_id"] for l in lives])
                    for l in lives:
                        g, read = games.get(l["video_id"], (None, False))
                        l["game"] = g
                        if core.judge_game(g, read, l.get("text", ""), kw) is False:
                            other.add(l["video_id"])
                # lives of other games: no screenshot, and they come in unticked
                todo = [v for v in names if v not in other and not (folder / names[v]).exists()]
                shots = {}
                if todo:
                    say(f"เปิด YouTube Studio เพื่อแคปภาพ {len(todo)} ไลฟ์…")
                    try:
                        shots = self.studio().capture(
                            todo, folder, names=names,
                            on_progress=lambda i, n, v: say(f"แคปภาพไลฟ์ {i}/{n}: {v}"))
                    except studio_capture.NeedLogin:
                        say("เบราว์เซอร์ยังไม่ได้ล็อกอิน YouTube • ตั้งค่า → YouTube → เปิดเพื่อล็อกอิน")
                ocr = {}
                for v, name in names.items():
                    if (folder / name).exists():
                        try:
                            ocr[v] = core.parse_screenshot(folder / name)
                        except Exception:
                            pass
                form_link = None
                try:
                    import discord_link
                    import formfeed
                    form_link, _ = formfeed.latest(self.settings, discord_link.find_youtube_form)
                except Exception:
                    pass
                self.after(0, lambda: self._autopilot_apply(lives, stats, names, shots, ocr, form_link, auto, on_done, other))
            except Exception as ex:
                msg = str(ex)
                self.after(0, lambda: self._autopilot_fail(msg, auto))
        threading.Thread(target=work, daemon=True).start()

    def _autopilot_apply(self, lives, stats, names, shots, ocr, form_link, auto, on_done, other=()):
        folder = Path(self.folder.get())
        by_id = {r.get("video_id"): r for r in self.records if r.get("video_id")}
        problems = []
        for l in lives:
            vid = l["video_id"]
            r = by_id.get(vid)
            if r is None:
                r = {"files": [], "use": vid not in other}
                self.records.append(r)
            avg, peak = stats.get(vid, (None, None))
            r.update(video_id=vid, title=l["title"], duration_h=l["duration_h"],
                     avg=None if avg is None else int(round(avg)),
                     peak=None if peak is None else int(round(peak)), source="api")
            name = names[vid]
            if (folder / name).exists() and name not in r["files"]:
                r["files"].append(name)
            note = "API + ภาพ" if (folder / name).exists() else "API (ยังไม่มีภาพ)"
            o = ocr.get(vid)
            if isinstance(shots.get(vid), str):
                note = shots[vid]
            elif o and o.get("avg") is not None and r["avg"] is not None and o["avg"] != r["avg"]:
                note = f"ภาพ Avg {o['avg']} ≠ API {r['avg']}"
                problems.append(vid)
            if r["avg"] is None:
                note = "API ยังไม่มีตัวเลข (ลองใหม่ภายหลัง)"
            if vid in other:
                note = (f"Game title: {l['game']} — " if l.get("game") else "") + \
                    "ไม่ใช่ Once Human? ไม่ได้แคปภาพ — คลิก ✓ ถ้าจะใช้"
            r["note"] = note
        if form_link and not self.drive_info.get("form_url"):
            self.drive_info["form_url"] = form_link
        if form_link and not self._full:
            handled = self.settings.setdefault("feed_handled", [])
            if form_link not in handled:
                handled.append(form_link)
                del handled[:-24]
        self.save_cache()
        self.refresh()
        self.calculate()
        self._auto_busy = False
        self.auto_btn.configure(state="normal", text="ดึงไลฟ์อัตโนมัติ")
        missing = sum(1 for v in names if v not in other and not (folder / names[v]).exists())
        msg = f"ดึงไลฟ์แล้ว {len(lives)} ไลฟ์"
        if other:
            msg += f" • ไม่ติ๊กให้ {len(other)} ไลฟ์ที่ไม่ใช่ Once Human"
        if missing:
            msg += f" • ยังไม่มีภาพ {missing} ไลฟ์ (แคปเองด้วยปุ่มลัดได้)"
        if problems:
            msg += " • ตัวเลขในภาพไม่ตรงกับ API บางไลฟ์ ตรวจในช่องสถานะ"
        self.status.set(msg)
        if self._full:
            return self._full_check(problems)

        def finish():
            if on_done:
                on_done()
            if auto:
                self.deiconify()
                self.lift()
                messagebox.showinfo(APP_TITLE, f"Autopilot: {Path(self.folder.get()).name} พร้อมแล้ว\n\n{msg}\n\n"
                                               "ตรวจผลลัพธ์ แล้วกด 06 กรอกฟอร์ม")
        d = self.drive() if auto else None
        if d is not None and d.logged_in():
            self.drive_upload(quiet=True, after=finish, fail=lambda why: (self.status.set(why), finish()))
        else:
            finish()

    def _autopilot_fail(self, msg, auto):
        self._auto_busy = False
        self.auto_btn.configure(state="normal", text="ดึงไลฟ์อัตโนมัติ")
        self.status.set(f"ดึงไลฟ์อัตโนมัติไม่สำเร็จ: {msg}")
        if self._full:
            return self._auto_end("retry", [f"ดึงไลฟ์ไม่สำเร็จ: {msg}"])
        if not auto:
            messagebox.showerror(APP_TITLE, f"ดึงไลฟ์อัตโนมัติไม่สำเร็จ\n{msg}")

    def _auto_tick(self):
        """Every 30 min: when a round has just ended, do it on its own."""
        try:
            parent = self.settings.get("rounds_parent")
            if not parent and self.folder.get():
                parent = str(Path(self.folder.get()).parent)  # next to the round you have open
            if self.settings.get("autopilot") and self.settings.get("autopilot_submit"):
                s, e = self.last_completed_period()
                if (parent and dialogs.round_name(s, e) not in self.settings.setdefault("autopilot_done", [])
                        and in_submit_window(e) and time.time() >= self._again_at):
                    self.full_auto(s, e, Path(parent))
            elif self.settings.get("autopilot") and parent and not self._auto_busy:
                s, e = self.last_completed_period()
                name = dialogs.round_name(s, e)
                done = self.settings.setdefault("autopilot_done", [])
                existing = self.find_round_folder(Path(parent), s, e) if name not in done else None
                if existing and self._round_uploaded(existing):
                    done.append(name)  # you already sent this round yourself
                    self.remember()
                elif name not in done and in_submit_window(e):
                    folder = existing or Path(parent) / name
                    folder.mkdir(parents=True, exist_ok=True)
                    self.open_folder(folder)

                    def mark():
                        done.append(name)
                        self.remember()
                    self.run_autopilot(auto=True, on_done=mark)
        finally:
            self.after(30 * 60 * 1000, self._auto_tick)

    # ------------------------------------------------------------ Full Auto (sends the form too)
    def ask_full_auto(self, parent):
        """The question shown before Full Auto is switched on, with what it will answer for you."""
        import autoui
        import formfill
        st = self.settings
        if not st.get("discord"):
            messagebox.showinfo("Full Auto", "ใส่ Discord username ก่อนครับ (ตัวช่วยตั้งค่า → ข้อมูลที่ใช้กรอกฟอร์ม)", parent=parent)
            return False
        perm = st.get("perm", "yes")
        return autoui.ask(parent, [f"Discord username: {st['discord']}", f"Region: {self.region.get()}",
                                   "Perm Items: " + (formfill.PERM_CHOICES["yes"] if perm == "yes" else
                                                     "No (เลือกเกิน / ไม่เกิน 20 ชม. ให้ตามชั่วโมงไลฟ์จริงของเดือนนั้น)"),
                                   "ชุดไลฟ์ที่โปรแกรมคำนวณว่าดีที่สุด พร้อมลิงก์ภาพใน Drive"])

    def _note_round(self, **kw):
        """Write something down in the round's file (None removes it). Safe from any thread."""
        folder = self._full[2]
        f = folder / CACHE_NAME
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            data = {"records": [], "drive": {}}
        for d in (data.setdefault("drive", {}), self.drive_info if self._full_open() else {}):
            for k, v in kw.items():
                if v is None:
                    d.pop(k, None)
                else:
                    d[k] = v
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    def _full_open(self):
        """The round Full Auto works on is still the one on screen."""
        return bool(self._full and self._folder_now == self._full[2])

    def _handled(self, link):
        handled = self.settings.setdefault("feed_handled", [])
        if link and link not in handled:
            handled.append(link)
            del handled[:-24]

    def full_auto(self, s, e, parent):
        """Form link → lives → pictures → best set → Drive → fill in → check → send. When
        something isn't ready yet it leaves the round alone and tries again later."""
        if self._auto_busy or self._full:
            return
        name = dialogs.round_name(s, e)
        folder = self.find_round_folder(parent, s, e) or parent / name
        self._full, self._folder_now = (s, e, folder), None
        try:
            info = json.loads((folder / CACHE_NAME).read_text(encoding="utf-8")).get("drive", {})
        except Exception:
            info = {}
        if info.get("submitted"):
            self.settings["autopilot_done"].append(name)
            self.remember()
            self._full = None
            return
        d, y = self.drive(), self.youtube()
        if not (y and d and d.logged_in() and y.logged_in()):
            return self._auto_end("held", ["ยังไม่ได้ล็อกอิน Google (Drive และ YouTube) ในหน้าตั้งค่า"])
        if info.get("form_url"):
            return self._full_start(info["form_url"])
        self.status.set("Full Auto: รอประกาศฟอร์มใน Discord…")
        st = dict(self.settings)

        def work():
            import discord_link
            import formfeed
            found, why = None, "ยังไม่มีประกาศฟอร์มของรอบนี้"
            try:
                found, _ = formfeed.latest(st, discord_link.find_youtube_form)
            except formfeed.NeedLogin:
                why = "ยังไม่ได้ล็อกอิน Discord โปรแกรมเลยหาลิงก์ฟอร์มเองไม่ได้ (ตั้งค่า → Discord)"
            except Exception as ex:
                why = f"เช็คประกาศใน Discord ไม่ได้: {ex}"
            if found in st.get("feed_handled", []):
                found = None  # last month's announcement
            self.after(0, lambda: self._full_start(found) if found else self._auto_end("wait", [why]))
        threading.Thread(target=work, daemon=True).start()

    def _full_start(self, link):
        folder = self._full[2]
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            return self._auto_end("retry", [f"สร้างโฟลเดอร์รอบไม่ได้: {ex}"])
        self.open_folder(folder)
        self._folder_now = folder
        self.drive_info["form_url"] = link
        self.save_cache()
        self.run_autopilot(auto=True)
        if not self._auto_busy:
            self._auto_end("retry", ["เริ่มดึงไลฟ์ไม่ได้"])

    def _full_ok(self):
        if Path(self.folder.get() or ".") != self._full[2]:
            self._folder_now = None
            self._auto_end("retry", ["มีการเปิดรอบอื่นระหว่างที่โปรแกรมทำงาน"])
            return False
        return True

    def _full_check(self, mismatched):
        """Lives are in. Everything there for the form?"""
        if not self._full_ok():
            return
        s, e, folder = self._full
        early = (today_pt() - e).days <= 3  # YouTube needs a day or two for the newest lives
        rules = self.rules()
        used = [r for r in self.records if r.get("use", True)]
        waiting = [r for r in used if (r.get("duration_h") or 0) >= 1 / 6 and r.get("avg") is None]
        if waiting:
            return self._auto_end("wait" if early else "held",
                                  [f"YouTube ยังไม่มีตัวเลข Average ของ {len(waiting)} ไลฟ์"])
        stop = []
        if not self.settings.get("discord"):
            stop.append("ยังไม่ได้ใส่ Discord username")
        if not self.settings.get("drive_share", True):
            stop.append("ปิดการแชร์โฟลเดอร์ Drive ไว้ ทีมงานจะเปิดภาพไม่ได้")
        chosen = self.best_set(warn=False)
        if not chosen:
            stop.append(f"ไม่มีชุดไลฟ์ที่เข้าเงื่อนไข (อย่างน้อย {rules['min_lives']} ไลฟ์ และ {rules['min_hours']:g} ชม.)")
        for l in chosen or []:
            if l.get("video_id") in mismatched:
                stop.append(f"ไลฟ์ #{l['no']} ตัวเลขในภาพไม่ตรงกับ YouTube")
        if stop:
            return self._auto_end("held", stop)
        bare = [f"#{l['no']}" for l in chosen if not any((folder / f).exists() for f in l.get("files", []))]
        if bare:
            return self._auto_end("retry" if early else "held", [f"ยังแคปภาพไลฟ์ {', '.join(bare)} ไม่ได้ "
                                  "(เช็คว่าเบราว์เซอร์ของโปรแกรมล็อกอิน YouTube Studio อยู่ และเป็นภาษาอังกฤษ)"])
        self.drive_upload(quiet=True, after=self._full_form,
                          fail=lambda why: self._auto_end("retry", [f"อัปขึ้น Drive ไม่สำเร็จ: {why}"]))

    def _full_form(self):
        import autoui
        import formfill
        if not self._full_ok():
            return
        s, e, folder = self._full
        name = dialogs.round_name(s, e)
        chosen, rules = self.best_set(warn=False), self.rules()
        perm = self.settings.get("perm", "yes")
        if perm != "yes":  # "No": over or under 20 hours this month
            total = sum(r.get("duration_h") or 0 for r in self.records if r.get("use", True))
            perm = "no_over" if total > 20 else "no_under"
        region, url = self.region.get(), self.drive_info.get("form_url", "")
        discord, drive = self.settings["discord"], self.drive_info.get("link", "")
        allow, studio = not self.drive_info.get("sending"), self.studio()
        say = lambda m: self.after(0, self.status.set, m)
        self.status.set("Full Auto: เปิดฟอร์ม…")

        def work():
            try:
                bad = []
                for l in chosen:
                    if l.get("source") != "api":  # id read from a picture
                        new, good = formfill.resolve_video_id(l.get("video_id") or "")
                        if good:
                            l["video_id"] = new
                        else:
                            bad.append(f"#{l['no']}")
                if bad:
                    self.after(0, lambda: self._auto_end("held", [f"ลิงก์ไลฟ์ {', '.join(bad)} เปิดไม่ได้"]))
                    return
                ans = formfill.build_answers(chosen, drive, discord, region, perm, rules["max_hours"])

                def approve(info, params):
                    lines = [f"ส่งไลฟ์รอบ {name}",
                             f"{len(chosen)} ไลฟ์  •  Average {ans['avg']}  •  ชั่วโมงรวม {ans['duration']}",
                             f"Discord {discord}  •  Region {region}" + (f"  •  {info['email']}" if info.get("email") else "")]
                    return autoui.approve(self, "Full Auto • OH CCV Calculator", lines,
                                          [f"#{l['no']}  Avg {l['avg']}  {l.get('title') or l['video_id']}" for l in chosen])
                res = studio.open_form(url, lambda q: formfill.match(q, ans), on_status=say, auto={
                    "period": (s, e), "must": formfill.MUST, "allow": allow, "approve": approve,
                    "proof": str(SETTINGS.parent / "sent" / name),
                    "before_send": lambda: self._note_round(sending=time.strftime("%Y-%m-%d %H:%M"))})
                self.after(0, lambda: self._auto_end(res["state"], res["reasons"], res))
            except Exception as ex:
                err = str(ex)
                self.after(0, lambda: self._auto_end("retry", [err]))
        threading.Thread(target=work, daemon=True).start()

    def _auto_end(self, state, reasons, res=None):
        """Finish a Full Auto run: remember what happened and tell you when you need to know."""
        import autoui
        s, e, folder = self._full
        res, name, why = res or {}, dialogs.round_name(s, e), " / ".join(reasons)
        link = self.drive_info.get("form_url") if self._full_open() else None
        now = time.strftime("%d/%m %H:%M")
        over = state in ("sent", "already", "held", "unknown")
        if over:
            done = self.settings.setdefault("autopilot_done", [])
            if name not in done:
                done.append(name)
        if over or state in ("wrong_round", "closed"):
            self._handled(link)
        if folder.is_dir():
            if state in ("sent", "already"):
                self._note_round(submitted=now, sending=None, edit_url=res.get("edit_url"), proof=res.get("proof") or None)
            elif state == "held":
                self._note_round(sending=None)
            elif state in ("wrong_round", "closed"):  # last month's form: keep looking for the new one
                self._note_round(form_url=None)
        self._full = None
        self.remember()
        try:
            with open(SETTINGS.parent / "check.log", "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M')} full auto {name}: {state} {why}\n")
        except OSError:
            pass

        def show(head, lines, ok=None):
            autoui.Result(self, "Full Auto • OH CCV Calculator", head, lines, ok, res.get("proof") or (), res.get("edit_url"))
        if state == "sent":
            self.status.set(f"Full Auto: ส่งฟอร์มรอบ {name} แล้ว ✓")
            extra = ["ช่องที่ไม่ได้กรอก (ไม่บังคับ): " + ", ".join(m.strip()[:40] for m in res["missed"])] if res.get("missed") else []
            return show("ส่งฟอร์มไลฟ์แล้ว", [f"รอบ {name}", "จะมีอีเมลยืนยันจาก Google Forms ส่งไปด้วย",
                                          "ถ้าอยากแก้ กด แก้คำตอบ ได้จนกว่าฟอร์มจะปิดรับ"] + extra, True)
        if state == "already":
            self.status.set(f"Full Auto: รอบ {name} ส่งไปก่อนแล้ว ไม่ส่งซ้ำ")
            return show("รอบนี้ส่งไปก่อนแล้ว", [f"รอบ {name}", "โปรแกรมไม่ได้ส่งทับให้"])
        if state == "held":
            self.status.set(f"Full Auto: ยังไม่ได้ส่งรอบ {name} — {why}")
            tail = "กรอกรอไว้ในเบราว์เซอร์แล้ว ตรวจแล้วกดส่งเองได้เลย" if res else "แก้แล้วกด 06 กรอกฟอร์ม ในโปรแกรม"
            return show("ยังไม่ได้ส่งฟอร์ม รอคุณตรวจ", [f"รอบ {name}"] + ["• " + r for r in reasons] + [tail], False)
        if state == "unknown":
            self.status.set(f"Full Auto: ไม่แน่ใจว่าส่งรอบ {name} สำเร็จไหม — ตรวจในเบราว์เซอร์")
            return show("ไม่แน่ใจว่าส่งสำเร็จไหม", [f"รอบ {name}"] + ["• " + r for r in reasons] +
                        ["เช็คว่ามีอีเมลยืนยันจาก Google Forms ไหม ถ้าไม่มี เปิดฟอร์มแล้วส่งเอง", "โปรแกรมจะไม่กดซ้ำให้"], False)

        # not this time: try again at the next check
        if state == "retry" or link:  # it opened browser windows: not every 30 minutes
            self._again_at = time.time() + (2 if state != "wait" else 6) * 3600
        if state in ("wrong_round", "closed"):
            self._again_at = 0
        self.status.set(f"Full Auto: {why} — จะลองใหม่เอง")
        ending = (today_pt() - e).days >= 4  # the form closes on the 15th PT
        key = f"{name}|{state}|{today_pt() if ending else ''}"
        if (ending or state == "retry" or res.get("unsure") or
                (state == "wait" and not self.settings.get("feed_token"))) and key != self._told:
            self._told = key
            tail = "ถ้ารอบนี้คุณส่งเองแล้ว กด เริ่มเดือนใหม่ ในโปรแกรม" if res.get("unsure") else "โปรแกรมจะลองใหม่เองในรอบเช็คถัดไป"
            return show("ใกล้ปิดรับฟอร์มแล้ว ยังไม่ได้ส่ง" if ending else "ยังส่งฟอร์มไม่ได้",
                        [f"รอบ {name}"] + ["• " + r for r in reasons] + [tail], False)
        if self.check_mode:  # opened by the quiet check and there is nothing to do yet
            self.after(500, self.destroy)

    @staticmethod
    def _round_uploaded(folder):
        try:
            data = json.loads((folder / CACHE_NAME).read_text(encoding="utf-8"))
            return bool(data.get("drive", {}).get("link"))
        except Exception:
            return False

    def find_round_folder(self, parent, s, e):
        """A folder you already made for this round, whatever you named it
        (e.g. '11 Nov - 10 Dec' as well as '11 Nov 2026 - 10 Dec 2026')."""
        try:
            for p in sorted(parent.iterdir()):
                if p.is_dir() and self.parse_round(p.name, e) == (s, e):
                    return p
        except OSError:
            pass
        return None

    def mark_current_period_done(self):
        """When autopilot is switched on, don't redo the round that already ended."""
        s, e = self.last_completed_period()
        done = self.settings.setdefault("autopilot_done", [])
        name = dialogs.round_name(s, e)
        if name not in done:
            done.append(name)

    # startup with Windows
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    RUN_NAME = "OH CCV Calculator"

    def _startup_cmd(self):
        import checkloop
        exe, args = checkloop.launch_cmd(__file__)
        return f'"{exe}" {args} --check'.replace("  ", " ")

    def startup_value(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                return winreg.QueryValueEx(k, self.RUN_NAME)[0]
        except OSError:
            return None

    def migrate_startup(self):
        """Older versions started minimized with Windows; now they start in quiet check mode."""
        v = self.startup_value() if sys.platform == "win32" else None
        if v and v != self._startup_cmd():
            self.set_startup(True)

    def startup_enabled(self):
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, self.RUN_NAME)
            return True
        except OSError:
            return False

    def set_startup(self, on):
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, self.RUN_NAME, 0, winreg.REG_SZ, self._startup_cmd())
                else:
                    try:
                        winreg.DeleteValue(k, self.RUN_NAME)
                    except OSError:
                        pass
            import checkloop
            threading.Thread(target=(lambda: checkloop.schedule_next(CHECK_TASK, __file__)) if on else
                             (lambda: checkloop.unschedule(CHECK_TASK)), daemon=True).start()
            return True
        except OSError:
            return False

    # ------------------------------------------------------------ updates
    def check_updates(self, manual=False):
        def work():
            try:
                info = updater.check_latest()
            except Exception as e:
                if manual:
                    msg = str(e)
                    self.after(0, lambda: messagebox.showwarning(APP_TITLE, f"เช็คอัปเดตไม่ได้: {msg}"))
                return
            if info is None:
                if manual:
                    self.after(0, lambda: messagebox.showinfo(APP_TITLE, f"ใช้เวอร์ชันล่าสุดอยู่แล้ว ({updater.APP_VERSION})"))
                return
            if not manual and self.settings.get("skip_version") == info["version"]:
                return
            self.after(0, lambda: dialogs.UpdateDialog(self, info))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ google drive
    def client_file(self):
        p = SETTINGS.parent / "client_secret.json"
        return p if p.exists() else None

    def set_client_file(self, f):
        import gdrive
        if not gdrive.check_client_file(f):
            messagebox.showerror(APP_TITLE, "ไฟล์นี้ไม่ใช่ OAuth client แบบ Desktop app\n(ต้องเป็นไฟล์ที่มีคำว่า \"installed\" อยู่ข้างใน)")
            return False
        dst = SETTINGS.parent / "client_secret.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(Path(f).read_text(encoding="utf-8"), encoding="utf-8")
        self._drive = None
        return True

    def _update_drive_lbl(self):
        link = self.drive_info.get("link")
        self.drive_lbl.configure(text=("อัปแล้ว • ลิงก์นี้จะใช้ในฟอร์ม" if link else "ยังไม่ได้อัป • ต้องอัปก่อนกรอกฟอร์ม"),
                                 text_color=TEAL if link else MUTED)

    def drive_parent_id(self):
        import gdrive
        return gdrive.parse_folder_id(self.settings.get("drive_parent", ""))

    def google_login_all(self):
        """One Google sign-in for Drive + YouTube (used by the setup wizard)."""
        import gdrive
        import ytapi
        from google_auth_oauthlib.flow import InstalledAppFlow
        cf = self.client_file()
        if not cf:
            raise RuntimeError("ยังไม่ได้เลือกไฟล์ client_secret.json")
        scopes = [gdrive.SCOPE_FULL if self.drive_parent_id() else gdrive.SCOPE_FILE] + ytapi.SCOPES
        flow = InstalledAppFlow.from_client_secrets_file(str(cf), scopes)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="ล็อกอินสำเร็จ ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย")
        for name in ("drive_token.json", "yt_token.json"):
            (SETTINGS.parent / name).write_text(creds.to_json(), encoding="utf-8")
        self._drive = None
        self._yt = None

    def drive(self):
        full = bool(self.drive_parent_id())
        if self._drive is None or self._drive_full != full:
            cf = self.client_file()
            if not cf:
                return None
            import gdrive
            self._drive = gdrive.Drive(cf, SETTINGS.parent / "drive_token.json", full_access=full)
            self._drive_full = full
        return self._drive

    def best_set(self, warn=True):
        """Lives in the best set (same rule the form uses: mean of each stream's Average)."""
        rules, region = self.rules(), self.region.get()
        lives = [r for r in self.records if r.get("use", True)
                 and r.get("duration_h") and r.get("avg") is not None]
        if len(lives) < rules["min_lives"]:
            if warn:
                messagebox.showwarning(APP_TITLE, f"ต้องมีไลฟ์ที่มีข้อมูลครบอย่างน้อย {rules['min_lives']} ไลฟ์")
            return None
        strict, capped = core.best_combos(lives, region, rules, "simple", top=1)
        best = (strict or capped or [None])[0]
        if best is None:
            if warn:
                messagebox.showwarning(APP_TITLE, "ไม่มีชุดไลฟ์ที่เข้าเงื่อนไขขั้นต่ำ")
            return None
        return sorted(best["lives"], key=lambda l: l["no"])

    def drive_upload(self, quiet=False, after=None, fail=None):
        fail = fail or (lambda why: None)
        folder = Path(self.folder.get()) if self.folder.get() else None
        if not folder or not folder.is_dir():
            messagebox.showwarning(APP_TITLE, "เลือกโฟลเดอร์ของรอบก่อนครับ")
            return
        d = self.drive()
        if d is None:
            if not quiet:
                messagebox.showinfo(APP_TITLE, "ต้องตั้งค่า Google Drive ก่อน (ทำครั้งเดียว)\nเปิดหน้าตั้งค่าให้นะครับ")
                dialogs.SettingsDialog(self)
            return fail("ยังไม่ได้ตั้งค่า Google Drive")
        if self._busy_drive:
            return fail("กำลังอัปขึ้น Drive อยู่แล้ว")
        chosen = self.best_set(warn=not quiet)
        if not chosen:
            return fail("ไม่มีชุดไลฟ์ที่เข้าเงื่อนไข")
        files = [folder / f for l in chosen for f in l.get("files", []) if (folder / f).exists()]
        no_img = [f"#{l['no']}" for l in chosen if not any((folder / f).exists() for f in l.get("files", []))]
        if no_img and not quiet:
            if not messagebox.askyesno(APP_TITLE, f"ไลฟ์ {', '.join(no_img)} ในชุดนี้ยังไม่มีภาพแคป\n"
                                                  "ฟอร์มต้องใช้ภาพเป็นหลักฐาน แนะนำให้แคปเพิ่มก่อน\n\nอัปเท่าที่มีไปก่อนไหม?"):
                return
        if not files:
            if not quiet:
                messagebox.showwarning(APP_TITLE, "ไม่พบไฟล์ภาพของชุดไลฟ์ที่เลือก")
            return fail("ไม่พบไฟล์ภาพของชุดไลฟ์ที่เลือก")
        if not quiet and not self.drive_parent_id():
            ans = messagebox.askyesnocancel(
                APP_TITLE, "ยังไม่ได้ตั้งโฟลเดอร์ปลายทางใน Drive\n\n"
                           "Yes = ตั้งโฟลเดอร์ปลายทางก่อน (เปิดหน้าตั้งค่า)\n"
                           "No = อัปไปไว้ที่ My Drive เลย")
            if ans is None:
                return
            if ans:
                dialogs.SettingsDialog(self)
                return
        if not quiet:
            nos = ", ".join(f"#{l['no']}" for l in chosen)
            dest = "โฟลเดอร์ปลายทางที่ตั้งไว้" if self.drive_parent_id() else "My Drive (ยังไม่ได้ตั้งโฟลเดอร์ปลายทาง)"
            if not messagebox.askyesno(APP_TITLE, f"อัปภาพของชุดที่ดีที่สุด {nos} ({len(files)} ไฟล์)\n"
                                                  f"ไปที่ {dest}\nในโฟลเดอร์ชื่อ \"{folder.name}\"\n\n"
                                                  "ภาพเก่าในโฟลเดอร์ Drive นี้ที่ไม่อยู่ในชุด จะถูกย้ายไปถังขยะ\nอัปเลยไหม?"):
                return
        self._busy_drive = True
        self.drive_btn.configure(state="disabled", text="กำลังอัป…")
        share = self.settings.get("drive_share", True)
        parent = self.drive_parent_id()

        def prog(i, n, name):
            self.after(0, lambda: (self.status.set(f"อัปขึ้น Drive {i}/{n}: {name}"), self.progress.set(i / n)))

        def work():
            try:
                fid, link, removed = d.upload_folder(folder, files, folder_id=self.drive_info.get("folder_id"),
                                                     parent_id=parent, share=share, progress=prog)
                self.after(0, lambda: (self._drive_done(fid, link, quiet, len(files), removed),
                                       after and after()))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: (self._drive_fail(msg, quiet), fail(msg)))
        threading.Thread(target=work, daemon=True).start()

    def _drive_done(self, fid, link, quiet, n=0, removed=0):
        self._busy_drive = False
        self.drive_btn.configure(state="normal", text="05  อัปขึ้น Drive")
        self.drive_info.update(folder_id=fid, link=link)
        self.save_cache()
        self._update_drive_lbl()
        self.clipboard_clear()
        self.clipboard_append(link)
        extra = f" • ย้ายภาพที่ไม่อยู่ในชุดไปถังขยะ {removed} ไฟล์" if removed else ""
        self.status.set(f"อัปขึ้น Drive แล้ว {n} ไฟล์{extra} • ลิงก์ถูกก๊อปไว้ในคลิปบอร์ด: {link}")
        if not quiet and messagebox.askyesno(APP_TITLE, f"อัปขึ้น Drive เรียบร้อย\n\n{link}\n\n(ก๊อปลิงก์ไว้แล้ว) เปิดดูในเบราว์เซอร์ไหม?"):
            import webbrowser
            webbrowser.open(link)

    def _drive_fail(self, msg, quiet):
        self._busy_drive = False
        self.drive_btn.configure(state="normal", text="05  อัปขึ้น Drive")
        self.status.set(f"อัปขึ้น Drive ไม่สำเร็จ: {msg}")
        if not quiet:
            messagebox.showerror(APP_TITLE, f"อัปขึ้น Drive ไม่สำเร็จ\n{msg}")

    # ------------------------------------------------------------ google form
    def open_form(self):
        chosen = self.best_set()
        if not chosen:
            return
        if not self.drive_info.get("link"):
            ans = messagebox.askyesnocancel(APP_TITLE, "ยังไม่ได้อัปภาพขึ้น Drive (ต้องใช้ลิงก์ Drive ในฟอร์ม)\n\n"
                                                       "Yes = อัปขึ้น Drive ก่อน แล้วเปิดหน้ากรอกฟอร์มให้\n"
                                                       "No = เปิดหน้ากรอกฟอร์มเลย (ใส่ลิงก์ภาพเอง)")
            if ans is None:
                return
            if ans:
                self.drive_upload(after=self.open_form)
                return
        dialogs.FormDialog(self, chosen, self.region.get(), self.rules()["max_hours"])

    def start_bridge(self):
        if self._bridge is None:
            import formfill
            self._bridge = formfill.Bridge(lambda: self.form_answers,
                                           lambda n, missed: self.after(0, self.form_filled, n, missed))
        return self._bridge.start()

    def form_filled(self, n, missed):
        msg = f"กรอกฟอร์มให้แล้ว {n} ช่อง ตรวจแล้วกด Submit ในเบราว์เซอร์ได้เลย"
        if missed:
            msg += "  •  ช่องที่ต้องกรอกเอง: " + ", ".join(m[:40] for m in missed)
        self.status.set(msg)

    def cache_path(self):
        return Path(self.folder.get()) / CACHE_NAME

    def load_cache(self):
        try:
            data = json.loads(self.cache_path().read_text(encoding="utf-8"))
            self.records = data.get("records", [])
            self.drive_info = data.get("drive", {})
            self._update_drive_lbl()
            self.refresh()
            self.status.set(f"โหลดข้อมูลที่เคยสแกนไว้ {len(self.records)} ไลฟ์ — กด สแกนภาพ ถ้ามีภาพใหม่")
        except Exception:
            self.records = []

    def save_cache(self):
        try:
            self.cache_path().write_text(json.dumps({"records": self.records, "drive": self.drive_info},
                                                    ensure_ascii=False, indent=1),
                                         encoding="utf-8")
        except Exception as e:
            self.status.set(f"บันทึกข้อมูลไม่ได้: {e}")

    def method(self):
        return self.METHODS.get(self.method_lbl.get(), "simple")

    def remember(self):
        self.settings.update(folder=self.folder.get(), region=self.region.get(),
                             rank=self.rank.get(),
                             method=self.method(), rules=self.rules())
        save_settings(self.settings)

    # ------------------------------------------------------------ scanning
    def scan(self, force=False, after=None):
        folder = Path(self.folder.get())
        if not folder.is_dir():
            messagebox.showwarning(APP_TITLE, "เลือกโฟลเดอร์ภาพก่อนครับ")
            return
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMG_EXT)
        if not files:
            messagebox.showinfo(APP_TITLE, "ไม่พบไฟล์ภาพในโฟลเดอร์นี้")
            return
        known = set()
        if not force:
            for r in self.records:
                known.update(r.get("files", []))
        todo = [p for p in files if p.name not in known]
        self.remember()
        self.scan_btn.configure(state="disabled", text="กำลังสแกน…")
        self.progress.set(0)

        def work():
            raw = []
            for i, p in enumerate(todo, 1):
                self.after(0, self.status.set, f"กำลังอ่านภาพ {i}/{len(todo)}: {p.name}")
                try:
                    r = core.parse_screenshot(p)
                except Exception as e:
                    r = {"video_id": None, "title": "", "duration_h": None,
                         "peak": None, "avg": None, "note": f"ผิดพลาด: {e}"}
                r["file"] = p.name
                raw.append(r)
                self.after(0, self.progress.set, i / max(1, len(todo)))
            self.after(0, self._scan_done, raw, force, {p.name for p in files}, after)

        threading.Thread(target=work, daemon=True).start()

    def _scan_done(self, raw, force, present, after=None):
        old = [] if force else [r for r in self.records
                                if any(f in present for f in r.get("files", []))]
        old_flat = [{**r, "file": " + ".join(r["files"])} for r in old]
        merged = core.merge_duplicates(old_flat + raw)
        recs = []
        for m in merged:
            files = [f.strip() for f in m["file"].split(" + ")]
            prev = next((r for r in old if r.get("files") == files), {})
            recs.append({"files": files, "video_id": m.get("video_id"),
                         "title": m.get("title", ""), "duration_h": m.get("duration_h"),
                         "peak": m.get("peak"), "avg": m.get("avg"),
                         "note": m.get("note", ""), "use": prev.get("use", True)})
        self.records = recs
        self.save_cache()
        self.refresh()
        self.progress.set(1)
        self.scan_btn.configure(state="normal", text="สแกนภาพ")
        bad = sum(1 for r in recs if r["duration_h"] is None or r["avg"] is None)
        msg = f"สแกนเสร็จ: {len(recs)} ไลฟ์"
        if bad:
            msg += f"  •  {bad} แถวขาดข้อมูล (แถวสีแดง) ดับเบิลคลิกเพื่อกรอกเอง หรือคลิก ✓ เพื่อตัดออก"
        self.status.set(msg)
        if after:
            after()

    # ------------------------------------------------------------ table
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.records):
            r["no"] = i + 1
            missing = r.get("duration_h") is None or r.get("avg") is None
            use = r.get("use", True)
            if missing:
                tags, note = ("warn",), r.get("note") or "ข้อมูลไม่ครบ"
            elif not use:
                tags, note = ("off",), "ไม่นับ"
            else:
                tags, note = (("odd",) if i % 2 else ()), (r.get("note") or "พร้อม")
            self.tree.insert("", "end", iid=str(i), tags=tags, values=(
                "✓" if use else "—", i + 1, " + ".join(r.get("files", [])),
                self.live_link(r).replace("https://", "") or "— ดับเบิลคลิกใส่ลิงก์",
                core.fmt_hours(r["duration_h"]) if r.get("duration_h") else "",
                "" if r.get("peak") is None else r["peak"],
                "" if r.get("avg") is None else r["avg"], note))
        n_use = sum(1 for r in self.records if r.get("use", True))
        self.count_chip.configure(text=f"{n_use}/{len(self.records)} ไลฟ์")

    @staticmethod
    def live_link(r):
        vid = r.get("video_id") or ""
        return f"https://youtube.com/live/{vid}" if len(vid) == 11 else ""

    def _cell(self, ev):
        if self.tree.identify_region(ev.x, ev.y) != "cell":
            return None, None, None
        colid = self.tree.identify_column(ev.x)
        return self.COLS[int(colid[1:]) - 1], self.tree.identify_row(ev.y), colid

    def on_click(self, ev):
        col, row, _ = self._cell(ev)
        if col == "link" and row:
            link = self.live_link(self.records[int(row)])
            if link:
                self.clipboard_clear()
                self.clipboard_append(link)
                self.status.set(f"ก๊อปลิงก์แล้ว: {link}  •  คลิกขวา = เปิดในเบราว์เซอร์  •  ดับเบิลคลิก = แก้ลิงก์")
            return
        if col == "use" and row:
            r = self.records[int(row)]
            r["use"] = not r.get("use", True)
            self.save_cache()
            self.refresh()

    def on_right(self, ev):
        col, row, _ = self._cell(ev)
        if col == "link" and row:
            link = self.live_link(self.records[int(row)])
            if link:
                import webbrowser
                webbrowser.open(link)

    def on_double(self, ev):
        col, row, colid = self._cell(ev)
        if col not in self.EDITABLE or not row:
            return
        x, y, w, h = self.tree.bbox(row, colid)
        e = tk.Entry(self.tree, justify="center", bg=CARD2, fg=TEXT, insertbackground=TEAL,
                     relief="flat", highlightthickness=2, highlightcolor=TEAL,
                     font=(FONT_NAME, 11, "bold"))
        e.place(x=x, y=y, width=w, height=h)
        e.insert(0, self.live_link(self.records[int(row)]) if col == "link" else self.tree.set(row, col))
        e.select_range(0, "end")
        e.focus()
        key = {"dur": "duration_h", "peak": "peak", "avg": "avg", "link": "video_id"}[col]

        def commit(_=None):
            val = e.get().strip()
            e.destroy()
            r = self.records[int(row)]
            try:
                if val == "":
                    r[key] = None
                elif col == "link":
                    import re as _re
                    m = _re.search(r"(?:v=|/live/|youtu\.be/|/video/)([A-Za-z0-9_-]{11})", val)
                    r[key] = m.group(1) if m else val
                elif col == "dur":
                    hrs = core.parse_duration(val)
                    r[key] = hrs if hrs is not None else float(val)
                else:
                    r[key] = float(val) if "." in val else int(val)
            except ValueError:
                messagebox.showwarning(APP_TITLE, "ใส่ตัวเลข หรือเวลาแบบ 1:39:41")
                return
            if r.get("duration_h") and r.get("avg") is not None:
                r["note"] = "แก้ค่าเอง"
            self.save_cache()
            self.refresh()

        e.bind("<Return>", commit)
        e.bind("<FocusOut>", commit)
        e.bind("<Escape>", lambda _: e.destroy())

    # ------------------------------------------------------------ calculate
    def rules(self):
        try:
            return {"min_lives": int(float(self.min_lives.get())),
                    "min_hours": float(self.min_h.get()),
                    "max_hours": float(self.max_h.get())}
        except ValueError:
            return dict(core.DEFAULT_RULES)

    def _clear_results(self):
        for w in self.res.winfo_children():
            w.destroy()

    def _empty_results(self):
        self._clear_results()
        ctk.CTkLabel(self.res, text="ยังไม่ได้คำนวณ",
                     font=F(13), text_color=MUTED).pack(pady=40)

    def _msg(self, text, color=MUTED, size=12, bold=False, pady=(4, 4)):
        ctk.CTkLabel(self.res, text=text, font=F(size, "bold" if bold else "normal"),
                     text_color=color, anchor="w", justify="left",
                     wraplength=480).pack(fill="x", padx=10, pady=pady)

    def calculate(self):
        self.remember()
        rules, region, method = self.rules(), self.region.get(), self.method()
        lives = [r for r in self.records if r.get("use", True)
                 and r.get("duration_h") and r.get("avg") is not None]
        skipped = [r for r in self.records if r.get("use", True) and r not in lives]
        self._clear_results()
        if len(lives) > 22:
            self._msg("ไลฟ์เยอะเกิน 22 รายการ คำนวณจะช้ามาก ตัดบางไลฟ์ออกก่อนครับ", RED, 13, True)
            return
        if len(lives) < rules["min_lives"]:
            self._msg(f"มีไลฟ์ที่ใช้ได้ {len(lives)} รายการ แต่ต้องมีอย่างน้อย {rules['min_lives']} ไลฟ์",
                      RED, 13, True, (20, 4))
            return

        if skipped:
            self._msg("ข้ามไป (ข้อมูลไม่ครบ): " + ", ".join(f"#{r['no']}" for r in skipped), RED)
        rank = self.rank.get()
        if rank not in core.live_reward_ranks():
            self._rank_info(rank, region, lives, method)
            return
        if not core.has_rates():
            self._status_banner("ยังไม่ได้ใส่เรทค่าไลฟ์",
                                "กด ไฟล์เรท… แล้วเลือก ccv_rules.json ที่กรอกเรทจากเอกสาร Creator Program ของคุณ "
                                "(ตอนนี้จัดอันดับตาม ACV อย่างเดียว)", PINK)

        strict, capped = core.best_combos(lives, region, rules, method, top=5)
        if strict:
            sub = f"≥{rules['min_lives']} ไลฟ์ • ≥{rules['min_hours']:g} ชม."
            if strict[0]["over"]:
                sub += f" • รวมเกิน {rules['max_hours']:g} ชม. → ในฟอร์มใส่ {int(rules['max_hours']):02d}:00:00"
            self._status_banner("ผ่านกฎ", sub, GREEN)
            results = strict
        else:
            self._status_banner("ยังไม่มีชุดที่ผ่านเงื่อนไข",
                                f"ต้องมีอย่างน้อย {rules['min_lives']} ไลฟ์ และรวมอย่างน้อย {rules['min_hours']:g} ชม.", PINK)
            results = capped

        if results:
            self._write_summary(results[0], region, rules, method, bool(strict))
            self._kpis(results[0], rules)
            for rank, r in enumerate(results, 1):
                self._result_card(rank, r, lives, region, rules, method)
        if not strict:
            hint = self.short_stream_hint(lives, region, rules, method)
            if hint:
                self._hint_card(*hint)

    def _rank_info(self, rank, region, lives, method):
        self._status_banner(f"{rank} ยังไม่มีค่าไลฟ์รายเดือน",
                            "Monthly Regular Task (จ่ายตาม ACV ต่อชั่วโมง) มีเฉพาะ Gold ที่เซ็นสัญญาแล้ว", PINK)
        b = ctk.CTkFrame(self.res, fg_color=CARD2, corner_radius=2, border_width=1, border_color=LINE)
        b.pack(fill="x", padx=6, pady=(0, 12))
        ctk.CTkLabel(b, text=f"สิ่งที่ {rank} ได้", font=F(12, "bold"), text_color=TEAL,
                     anchor="w").pack(fill="x", padx=14, pady=(12, 4))
        for t in core.rank_tasks(rank) or ["(ไม่ได้ระบุในไฟล์เรท)"]:
            ctk.CTkLabel(b, text="–  " + t, font=F(12), text_color=TEXT, anchor="w",
                         justify="left").pack(fill="x", padx=14)
        hrs = sum(l["duration_h"] for l in lives)
        acv = core.evaluate(lives, region, core.DEFAULT_RULES, method)["acv"]
        ctk.CTkFrame(b, height=1, fg_color=LINE).pack(fill="x", padx=14, pady=10)
        for k, v in (("ไลฟ์ที่นับ", f"{len(lives)}"), ("ชั่วโมงรวม", core.fmt_hours(hrs)),
                     ("ACV รวมทุกไลฟ์", f"{acv:.1f}")):
            rr = ctk.CTkFrame(b, fg_color="transparent")
            rr.pack(fill="x", padx=14)
            ctk.CTkLabel(rr, text=k, font=F(12), text_color=MUTED).pack(side="left")
            ctk.CTkLabel(rr, text=v, font=M(13), text_color=TEXT).pack(side="right")
        ctk.CTkFrame(b, height=12, fg_color="transparent").pack()

        rks = core.ranks()
        if rank not in rks or rks.index(rank) + 1 >= len(rks):
            return
        nxt = rks[rks.index(rank) + 1]
        ctk.CTkLabel(self.res, text=f"เกณฑ์ขึ้น {nxt}  ({region})", font=F(13, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=8, pady=(4, 4))
        for t in core.rank_standards(nxt, region) or ["(ไม่ได้ระบุในไฟล์เรท)"]:
            ctk.CTkLabel(self.res, text="–  " + t, font=F(12), text_color=MUTED, anchor="w",
                         justify="left", wraplength=340).pack(fill="x", padx=8)
        ctk.CTkLabel(self.res, text="ผ่านแค่แพลตฟอร์มเดียวก็สมัครได้ / รีวิวแรงค์ทุกเดือน วันที่ 25 ถึง 5 ของเดือนถัดไป",
                     font=F(11), text_color=MUTED, anchor="w", justify="left",
                     wraplength=440).pack(fill="x", padx=8, pady=(8, 0))

    def _write_summary(self, r, region, rules, method, ok):
        """Save the best set as ccv_result.txt in the round folder (kept local, not uploaded)."""
        try:
            lines = [f"OH CCV Calculator {updater.APP_VERSION}",
                     f"Rank {self.rank.get()} / Region {region} / ACV แบบ{'ถ่วงตามชั่วโมง' if method == 'weighted' else 'เฉลี่ยรายไลฟ์'}",
                     ("ผ่านกฎ" + (f" (รวมเกิน {rules['max_hours']:g} ชม. ในฟอร์มใส่ {int(rules['max_hours']):02d}:00:00)" if r["over"] else "")) if ok else "ยังไม่มีชุดที่ผ่านเงื่อนไข", "",
                     f"ชุดที่แนะนำ: {len(r['lives'])} ไลฟ์ รวม {core.fmt_hours(r['hours'])} ชม. ACV {r['acv']:.1f}"]
            for l in sorted(r["lives"], key=lambda l: l["no"]):
                lines.append(f"  #{l['no']}  {core.fmt_hours(l['duration_h'])}  Peak {l.get('peak') or '-'}  "
                             f"Avg {l['avg']}  {' + '.join(l.get('files', []))}")
            lines += ["", f"เรท {r['rate']:g}/ชม. x {r['paid_hours']:.2f} = {r['pay']:.2f}  + Crystgin {r['crystgin']:,}"]
            (Path(self.folder.get()) / "ccv_result.txt").write_text("\n".join(lines), encoding="utf-8")
        except Exception:
            pass

    def _status_banner(self, title, sub, color):
        b = ctk.CTkFrame(self.res, fg_color="transparent")
        b.pack(fill="x", padx=6, pady=(6, 10))
        ctk.CTkFrame(b, width=4, height=10, fg_color=color, corner_radius=0).pack(side="left", fill="y")
        box = ctk.CTkFrame(b, fg_color="transparent")
        box.pack(side="left", fill="x", padx=10)
        ctk.CTkLabel(box, text=title, text_color=color, font=F(14, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(box, text=sub, text_color=MUTED, font=F(11), anchor="w",
                     justify="left", wraplength=300).pack(fill="x")

    def _kpis(self, r, rules):
        # one big "receipt" block for the best set instead of dashboard tiles
        b = ctk.CTkFrame(self.res, fg_color=CARD2, corner_radius=2, border_width=1, border_color=TEAL)
        b.pack(fill="x", padx=6, pady=(0, 12))
        top = ctk.CTkFrame(b, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkLabel(top, text="ส่งชุดนี้", font=F(12, "bold"), text_color=TEAL).pack(side="left")
        ctk.CTkLabel(top, text=f"ACV {r['acv']:.1f}", font=M(13), text_color=TEXT).pack(side="right")
        nos = "  ".join(f"#{l['no']}" for l in sorted(r["lives"], key=lambda l: l["no"]))
        ctk.CTkLabel(b, text=nos, font=M(26), text_color=TEXT, anchor="w").pack(fill="x", padx=14, pady=(2, 2))
        line = ctk.CTkFrame(b, height=1, fg_color=LINE)
        line.pack(fill="x", padx=14, pady=6)
        rows = (("ชั่วโมงรวม", core.fmt_hours(r["hours"])),
                ("ชั่วโมงที่นับ", f"{r['paid_hours']:.2f}"),
                ("เรทต่อชั่วโมง", f"{r['rate']:g}"),
                ("Crystgin", f"{r['crystgin']:,}"))
        for k, v in rows:
            rr = ctk.CTkFrame(b, fg_color="transparent")
            rr.pack(fill="x", padx=14)
            ctk.CTkLabel(rr, text=k, font=F(12), text_color=MUTED).pack(side="left")
            ctk.CTkLabel(rr, text=v, font=M(13), text_color=TEXT).pack(side="right")
        tot = ctk.CTkFrame(b, fg_color="transparent")
        tot.pack(fill="x", padx=14, pady=(8, 12))
        ctk.CTkLabel(tot, text="รายได้โดยประมาณ", font=F(13, "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(tot, text=f"{r['pay']:.2f}", font=M(24), text_color=PINK).pack(side="right")

    def _result_card(self, rank, r, lives, region, rules, method):
        if rank == 1:
            hdr = ctk.CTkFrame(self.res, fg_color="transparent")
            hdr.pack(fill="x", padx=6, pady=(4, 2))
            for txt, w in (("อันดับ", 52), ("ไลฟ์ที่ใช้", 0), ("ACV", 60), ("รายได้", 70)):
                ctk.CTkLabel(hdr, text=txt, font=F(10), text_color=MUTED, width=w,
                             anchor="w" if w == 0 else "e").pack(side="left", fill="x", expand=(w == 0))
        row = ctk.CTkFrame(self.res, fg_color="transparent")
        row.pack(fill="x", padx=6)
        col = TEAL if rank == 1 else TEXT
        ctk.CTkLabel(row, text=f"{rank:02d}", font=M(14), text_color=col, width=52, anchor="w").pack(side="left")
        lv = ctk.CTkFrame(row, fg_color="transparent")
        lv.pack(side="left", fill="x", expand=True, pady=6)
        used = {id(l) for l in r["lives"]}
        for l in sorted(lives, key=lambda l: l["no"]):
            on = id(l) in used
            chip(lv, f"{l['no']}", TEAL_D if on else CARD, BG if on else "#4A5158", 11).pack(side="left", padx=1)
        ctk.CTkLabel(row, text=f"{r['acv']:.1f}", font=M(13), text_color=col, width=60, anchor="e").pack(side="left")
        ctk.CTkLabel(row, text=f"{r['pay']:.0f}", font=M(13), text_color=PINK if rank == 1 else TEXT,
                     width=70, anchor="e").pack(side="left")
        other = "simple" if method == "weighted" else "weighted"
        alt = core.evaluate(r["lives"], region, rules, other)["acv"]
        oname = "เฉลี่ยรายไลฟ์" if other == "simple" else "ถ่วงชั่วโมง"
        over = f" / เกิน {core.fmt_hours(r['over'])}" if r["over"] else ""
        ctk.CTkLabel(self.res, text=(f"{core.fmt_hours(r['hours'])} ชม. / {len(r['lives'])} ไลฟ์{over}\n"
                                     f"เรท {core.tier_label(r['acv'], region)} = {r['rate']:g}/ชม.\n"
                                     f"Crystgin {r['crystgin']:,} / ถ้าคิดแบบ{oname} {alt:.1f}"),
                     font=F(11), text_color=MUTED, anchor="w", justify="left").pack(fill="x", padx=(64, 6))
        ctk.CTkFrame(self.res, height=1, fg_color=LINE).pack(fill="x", padx=6, pady=(6, 0))

    def _hint_card(self, combo, room):
        c = ctk.CTkFrame(self.res, fg_color="transparent")
        c.pack(fill="x", padx=6, pady=(14, 4))
        ctk.CTkFrame(c, width=4, height=10, fg_color=PINK, corner_radius=0).pack(side="left", fill="y")
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(side="left", fill="x", padx=10)
        ctk.CTkLabel(box, text="ถ้ายังไลฟ์เพิ่มได้อีก 1 ครั้งในรอบนี้", font=F(13, "bold"),
                     text_color=PINK, anchor="w").pack(fill="x")
        nos = ", ".join(f"#{l['no']}" for l in sorted(combo["lives"], key=lambda l: l["no"]))
        ctk.CTkLabel(box, text=(f"ใช้ {nos} รวม {core.fmt_hours(combo['hours'])} ชม. ACV {combo['acv']:.1f}\n"
                                f"ไลฟ์ใหม่ยาวได้ไม่เกิน {core.fmt_hours(room)} ชม. (เผื่อไว้ 5–10 นาที)"),
                     font=F(12), text_color=TEXT, justify="left", anchor="w").pack(fill="x")

    @staticmethod
    def short_stream_hint(lives, region, rules, method):
        """Best set that still leaves room for one more stream within max hours."""
        need = rules["min_lives"] - 1
        if need < 1 or len(lives) < need:
            return None
        best = None
        for k in range(need, len(lives) + 1):
            for combo in itertools.combinations(lives, k):
                hrs = sum(l["duration_h"] for l in combo)
                room = rules["max_hours"] - hrs
                if room < 0.5:
                    continue
                r = core.evaluate(list(combo), region, rules, method)
                key = (r["rate"], r["acv"])
                if best is None or key > best[0]:
                    best = (key, r, room)
        return (best[1], best[2]) if best else None


def run_check():
    """--check: a quiet look for a new form announcement. True when there is work to do
    (the program then opens and Autopilot runs), else False (the program exits)."""
    import checkloop
    import discord_link
    st = load_settings()
    log = checkloop.log_to(SETTINGS.parent / "check.log")
    if not st.get("autopilot"):
        log("autopilot is off → exit")
        return False
    checkloop.schedule_next(CHECK_TASK, __file__)
    if not st.get("rounds_parent"):
        log("no rounds folder set yet → exit")
        return False
    s, e = App.last_completed_period()
    name = dialogs.round_name(s, e)
    if name in st.get("autopilot_done", []) or not in_submit_window(e):
        log(f"{name} done or outside the submission days → exit, next check in {checkloop.EVERY_HOURS} h")
        return False
    state, link = checkloop.wait_for_alert(st, discord_link.find_youtube_form, log=log)
    if state == "none" and st.get("autopilot_submit") and (today_pt() - e).days >= 4:
        log(f"{name}: not sent yet and the form closes soon → open and say so")
        return True
    if state == "none":
        log(f"no new announcement → exit, next check in {checkloop.EVERY_HOURS} h")
        return False
    log(f"{name}: {'new announcement ' + link if link else 'not signed in to Discord, round ended'} → run")
    return True


if __name__ == "__main__":
    import checkloop
    if "--check" in sys.argv:
        if not checkloop.hold_instance(INSTANCE_PORT):
            sys.exit(0)  # already open: that copy checks by itself
        if not run_check():
            sys.exit(0)
        app = App()  # Autopilot starts by itself a few seconds after opening
        app.check_mode = True
        app.iconify()
    else:
        checkloop.hold_instance(INSTANCE_PORT)
        app = App()
        if "--minimized" in sys.argv:
            app.after(200, app.iconify)
    app.after(3000, app.migrate_startup)
    app.mainloop()
