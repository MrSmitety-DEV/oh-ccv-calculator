"""Dialogs: new round folder (calendar), settings, update prompt."""
import datetime as dt
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import ccv_core as core
import snip
import updater
from theme import BG, CARD, CARD2, F, LINE, M, MUTED, PINK, PINK_D, TEAL, TEAL_D, TEXT

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
GUIDE_URL = f"https://github.com/{updater.REPO}#google-drive"


def fmt_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def round_name(a, b):
    return f"{fmt_date(a)} - {fmt_date(b)}"


def current_period(today=None, start_day=11):
    """Activity window: start_day of this month → start_day-1 of next month."""
    t = today or dt.date.today()
    if t.day >= start_day:
        s = t.replace(day=start_day)
    else:
        prev = (t.replace(day=1) - dt.timedelta(days=1))
        s = prev.replace(day=start_day)
    nm = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return s, nm.replace(day=start_day - 1)


def _btn(parent, text, cmd, kind="ghost", **kw):
    style = {"ghost": dict(fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                           text_color=TEXT),
             "pink": dict(fg_color=PINK, hover_color=PINK_D, text_color=TEXT),
             "teal": dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG)}[kind]
    kw.setdefault("height", 36)
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3,
                         font=F(12, "bold" if kind != "ghost" else "normal"), **style, **kw)


class _Dialog(ctk.CTkToplevel):
    def __init__(self, master, title, size):
        super().__init__(master, fg_color=BG)
        self.title(title)
        w, h = (int(v) for v in size.split("x"))
        try:
            master.update_idletasks()
            x = master.winfo_rootx() + (master.winfo_width() - w) // 2
            y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 3)
            self.geometry(f"{size}+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            self.geometry(size)
        self.resizable(False, False)
        self.transient(master)
        self.after(50, self._modal)

    def _modal(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def section(self, text):
        ctk.CTkLabel(getattr(self, "body", self), text=text, font=F(12, "bold"), text_color=TEAL,
                     anchor="w").pack(fill="x", padx=20, pady=(16, 6))


# ---------------------------------------------------------------- calendar
class MiniCalendar(ctk.CTkFrame):
    """Small month calendar (replaces tkcalendar, which pulls in 36 MB of locale data)."""
    DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def __init__(self, master, date, on_select=None):
        super().__init__(master, fg_color=CARD, corner_radius=3, border_width=1, border_color=LINE)
        self.sel = date
        self.view = date.replace(day=1)
        self.on_select = on_select
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(6, 2))
        ctk.CTkButton(head, text="‹", width=28, height=26, corner_radius=3, fg_color=CARD2,
                      hover_color=LINE, command=lambda: self._move(-1)).pack(side="left")
        self.title_lbl = ctk.CTkLabel(head, text="", font=F(13, "bold"), text_color=TEXT)
        self.title_lbl.pack(side="left", expand=True)
        ctk.CTkButton(head, text="›", width=28, height=26, corner_radius=3, fg_color=CARD2,
                      hover_color=LINE, command=lambda: self._move(1)).pack(side="right")
        self.grid_f = ctk.CTkFrame(self, fg_color="transparent")
        self.grid_f.pack(padx=6, pady=(0, 6))
        for c, d in enumerate(self.DAYS):
            ctk.CTkLabel(self.grid_f, text=d, width=36, font=F(11), text_color=MUTED).grid(row=0, column=c)
        self.cells = []
        for r in range(6):
            for c in range(7):
                b = ctk.CTkButton(self.grid_f, text="", width=36, height=28, corner_radius=3,
                                  fg_color="transparent", hover_color=LINE, font=F(12))
                b.grid(row=r + 1, column=c, padx=1, pady=1)
                self.cells.append(b)
        self._render()

    def _move(self, step):
        m = self.view.month - 1 + step
        self.view = self.view.replace(year=self.view.year + m // 12, month=m % 12 + 1)
        self._render()

    def _render(self):
        self.title_lbl.configure(text=f"{MONTHS[self.view.month - 1]} {self.view.year}")
        first = self.view - dt.timedelta(days=self.view.weekday())
        for i, b in enumerate(self.cells):
            d = first + dt.timedelta(days=i)
            inside = d.month == self.view.month
            chosen = d == self.sel
            b.configure(text=str(d.day), command=lambda d=d: self._pick(d),
                        fg_color=TEAL_D if chosen else "transparent",
                        text_color=BG if chosen else (TEXT if inside else "#4A5158"))

    def _pick(self, d):
        self.sel = d
        if d.month != self.view.month:
            self.view = d.replace(day=1)
        self._render()
        if self.on_select:
            self.on_select()

    def selection_get(self):
        return self.sel


# ---------------------------------------------------------------- new round
class RoundDialog(_Dialog):
    """Pick start/end dates on calendars, name the folder, create it."""

    def __init__(self, master, parent_dir, on_created, ref_date=None):
        super().__init__(master, "สร้างโฟลเดอร์รอบใหม่", "660x600")
        self.on_created = on_created
        s, e = current_period(ref_date)

        self.section("ช่วงวันที่ของรอบ")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(padx=20)
        self.cals = []
        for label, d in (("เริ่ม", s), ("สิ้นสุด", e)):
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side="left", padx=8)
            ctk.CTkLabel(box, text=label, font=F(12), text_color=MUTED).pack(anchor="w")
            c = MiniCalendar(box, d, on_select=self._update_name)
            c.pack()
            self.cals.append(c)

        self.section("ชื่อโฟลเดอร์")
        self.name = tk.StringVar(value=round_name(s, e))
        ctk.CTkEntry(self, textvariable=self.name, height=38, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(14, "bold")).pack(fill="x", padx=20)

        self.section("สร้างไว้ใน")
        pr = ctk.CTkFrame(self, fg_color="transparent")
        pr.pack(fill="x", padx=20)
        self.parent = tk.StringVar(value=str(parent_dir))
        ctk.CTkEntry(pr, textvariable=self.parent, height=36, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(12)).pack(side="left", fill="x", expand=True, padx=(0, 8))
        _btn(pr, "เลือก…", self._pick_parent, width=80).pack(side="left")

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=20, side="bottom")
        _btn(foot, "สร้างและใช้โฟลเดอร์นี้", self._create, "teal", width=200).pack(side="right")
        _btn(foot, "ยกเลิก", self.destroy, width=90).pack(side="right", padx=8)

    def _dates(self):
        return [c.selection_get() for c in self.cals]

    def _update_name(self):
        a, b = self._dates()
        if b < a:
            a, b = b, a
        self.name.set(round_name(a, b))

    def _pick_parent(self):
        d = filedialog.askdirectory(initialdir=self.parent.get() or None, parent=self)
        if d:
            self.parent.set(d)

    def _create(self):
        name = self.name.get().strip()
        bad = set('\\/:*?"<>|')
        if not name or any(ch in bad for ch in name):
            messagebox.showwarning("ชื่อโฟลเดอร์", 'ชื่อโฟลเดอร์ห้ามว่าง และห้ามมี \\ / : * ? " < > |', parent=self)
            return
        path = Path(self.parent.get()) / name
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror("สร้างโฟลเดอร์ไม่ได้", str(e), parent=self)
            return
        self.destroy()
        self.on_created(path)


# ---------------------------------------------------------------- settings
class SettingsDialog(_Dialog):
    def __init__(self, app):
        super().__init__(app, "ตั้งค่า", "600x760")
        self.app = app
        st = app.settings
        _btn(self, "ปิด", self.destroy, "teal", width=100).pack(side="bottom", anchor="e", padx=20, pady=14)
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=LINE)
        self.body.pack(fill="both", expand=True)

        wz = ctk.CTkFrame(self.body, fg_color="transparent")
        wz.pack(fill="x", padx=20, pady=(14, 0))
        ctk.CTkLabel(wz, text="ตั้งค่าไม่ครบ หรือเพิ่งเริ่มใช้?", font=F(12), text_color=MUTED).pack(side="left")
        _btn(wz, "เปิดตัวช่วยตั้งค่า", lambda: (self.destroy(), app.open_wizard()), "teal",
             width=150, height=32).pack(side="right")

        # hotkey
        self.section("ปุ่มลัดแคปภาพ")
        hk = ctk.CTkFrame(self.body, fg_color="transparent")
        hk.pack(fill="x", padx=20)
        self.hk_lbl = ctk.CTkLabel(hk, text=snip.pretty(st.get("hotkey", app.DEFAULT_HOTKEY)),
                                   font=M(16), text_color=TEXT, fg_color=CARD2, corner_radius=3,
                                   width=200, height=36)
        self.hk_lbl.pack(side="left")
        self.hk_btn = _btn(hk, "ตั้งปุ่มใหม่", self._record, width=110)
        self.hk_btn.pack(side="left", padx=8)
        ctk.CTkLabel(self.body, text="ใช้ได้ตอนที่โปรแกรมอื่นเปิดอยู่ด้านหน้า ต้องมี Ctrl / Alt / Shift หรือใช้ปุ่ม F1–F12",
                     font=F(11), text_color=MUTED, anchor="w").pack(fill="x", padx=20, pady=(4, 0))

        # updates
        self.section("อัปเดตโปรแกรม")
        up = ctk.CTkFrame(self.body, fg_color="transparent")
        up.pack(fill="x", padx=20)
        self.chk_upd = tk.BooleanVar(value=st.get("check_updates", True))
        ctk.CTkSwitch(up, text="เช็คอัปเดตตอนเปิดโปรแกรม", variable=self.chk_upd, font=F(12),
                      progress_color=TEAL_D, command=self._save_toggles).pack(side="left")
        _btn(up, "เช็คตอนนี้", lambda: app.check_updates(manual=True), width=100).pack(side="right")
        ctk.CTkLabel(self.body, text=f"เวอร์ชันที่ใช้อยู่ {updater.APP_VERSION}", font=F(11),
                     text_color=MUTED, anchor="w").pack(fill="x", padx=20, pady=(4, 0))

        # google drive
        self.section("Google Drive")
        cf = ctk.CTkFrame(self.body, fg_color="transparent")
        cf.pack(fill="x", padx=20)
        self.client_lbl = ctk.CTkLabel(cf, text="", font=F(12), text_color=MUTED, anchor="w")
        self.client_lbl.pack(side="left", fill="x", expand=True)
        _btn(cf, "เลือกไฟล์ client_secret…", self._pick_client, width=180).pack(side="right")
        lg = ctk.CTkFrame(self.body, fg_color="transparent")
        lg.pack(fill="x", padx=20, pady=(8, 0))
        self.login_lbl = ctk.CTkLabel(lg, text="", font=F(12), text_color=TEXT, anchor="w")
        self.login_lbl.pack(side="left", fill="x", expand=True)
        self.login_btn = _btn(lg, "ล็อกอิน Google", self._login, "pink", width=140)
        self.login_btn.pack(side="right")
        ctk.CTkLabel(self.body, text="โฟลเดอร์ปลายทางใน Drive (วางลิงก์โฟลเดอร์)", font=F(12), text_color=MUTED,
                     anchor="w").pack(fill="x", padx=20, pady=(10, 2))
        pf = ctk.CTkFrame(self.body, fg_color="transparent")
        pf.pack(fill="x", padx=20)
        self.parent_link = tk.StringVar(value=st.get("drive_parent", ""))
        ctk.CTkEntry(pf, textvariable=self.parent_link, height=34, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(11),
                     placeholder_text="https://drive.google.com/drive/folders/…").pack(side="left", fill="x", expand=True)
        _btn(pf, "บันทึก/ตรวจ", self._save_parent, width=100, height=34).pack(side="left", padx=(6, 0))
        self.parent_lbl = ctk.CTkLabel(self.body, text="ว่างไว้ = สร้างไว้ที่ My Drive", font=F(11),
                                       text_color=MUTED, anchor="w")
        self.parent_lbl.pack(fill="x", padx=20)
        self.share = tk.BooleanVar(value=st.get("drive_share", True))
        ctk.CTkSwitch(self.body, text="แชร์โฟลเดอร์ให้ทุกคนที่มีลิงก์ดูได้", variable=self.share, font=F(12),
                      progress_color=TEAL_D, command=self._save_toggles).pack(anchor="w", padx=20, pady=(12, 0))
        self.auto_up = tk.BooleanVar(value=st.get("drive_auto", False))
        ctk.CTkSwitch(self.body, text="อัปขึ้น Drive อัตโนมัติหลังแคปภาพ", variable=self.auto_up, font=F(12),
                      progress_color=TEAL_D, command=self._save_toggles).pack(anchor="w", padx=20, pady=(8, 0))
        link = ctk.CTkLabel(self.body, text="วิธีสร้างไฟล์ client_secret.json (ทำครั้งเดียว)", font=F(11, "bold"),
                            text_color=TEAL, cursor="hand2", anchor="w")
        link.pack(fill="x", padx=20, pady=(10, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(GUIDE_URL))

        self._build_autopilot(st)
        self._refresh_drive()

    # ------------------------------------------------------------ autopilot
    def _build_autopilot(self, st):
        B = self.body
        self.section("YouTube (ดึงไลฟ์อัตโนมัติ)")
        r1 = ctk.CTkFrame(B, fg_color="transparent")
        r1.pack(fill="x", padx=20)
        self.yt_lbl = ctk.CTkLabel(r1, text="", font=F(12), text_color=TEXT, anchor="w")
        self.yt_lbl.pack(side="left", fill="x", expand=True)
        self.yt_btn = _btn(r1, "ล็อกอิน YouTube API", self._yt_login, "pink", width=160)
        self.yt_btn.pack(side="right")
        r2 = ctk.CTkFrame(B, fg_color="transparent")
        r2.pack(fill="x", padx=20, pady=(8, 0))
        ctk.CTkLabel(r2, text="เบราว์เซอร์สำหรับแคป YouTube Studio", font=F(12), text_color=TEXT,
                     anchor="w").pack(side="left", fill="x", expand=True)
        _btn(r2, "เปิดเพื่อล็อกอิน", self.app.studio_login, width=160).pack(side="right")
        names = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge"}
        self.browser = tk.StringVar(value=names.get(st.get("studio_browser", "brave"), "Brave"))
        ctk.CTkSegmentedButton(B, values=list(names.values()), variable=self.browser, height=32,
                               corner_radius=3, font=F(12), selected_color=TEAL_D,
                               selected_hover_color=TEAL_D, unselected_color=CARD2, fg_color=CARD2,
                               command=lambda v: (self.app.settings.update(
                                   studio_browser={b: a for a, b in names.items()}[v]), self.app.remember())
                               ).pack(anchor="w", padx=20, pady=(6, 0))
        ctk.CTkLabel(B, text="API ใช้ไฟล์ client_secret เดียวกับ Drive (ต้องเปิด YouTube Data API v3 และ YouTube Analytics API)\n"
                             "เบราว์เซอร์แคปภาพ: ใช้โปรไฟล์แยกของโปรแกรม (ไม่ปนกับที่ใช้ประจำ) ล็อกอิน YouTube ครั้งเดียว แล้วปิดหน้าต่าง",
                     font=F(11), text_color=MUTED, anchor="w", justify="left").pack(fill="x", padx=20, pady=(4, 0))

        self.section("Autopilot")
        self.auto_run = tk.BooleanVar(value=st.get("autopilot", False))
        ctk.CTkSwitch(B, text="ทำงานเองเมื่อจบรอบ (วันที่ 11 ตามเวลา PT)",
                      variable=self.auto_run, font=F(12), progress_color=TEAL_D,
                      command=self._save_auto).pack(anchor="w", padx=20)
        ctk.CTkLabel(B, text="สร้างโฟลเดอร์รอบ → ดึงไลฟ์ → แคปภาพ → คำนวณ → อัปขึ้น Drive → แจ้งเตือนให้กรอกฟอร์ม\n"
                             "(โปรแกรมต้องเปิดอยู่ ถ้าเปิดทีหลัง จะทำงานตอนเปิด)",
                     font=F(11), text_color=MUTED, anchor="w", justify="left").pack(fill="x", padx=48)
        self.startup = tk.BooleanVar(value=self.app.startup_enabled())
        ctk.CTkSwitch(B, text="เปิดโปรแกรมพร้อม Windows (ย่อไว้ที่ทาสก์บาร์)", variable=self.startup, font=F(12),
                      progress_color=TEAL_D, command=self._save_startup).pack(anchor="w", padx=20, pady=(8, 0))

        self.section("กรองเฉพาะเกม")
        self.gf = tk.BooleanVar(value=st.get("game_filter", True))
        self.gk = tk.StringVar(value=st.get("game_keywords", core.DEFAULT_GAME_KEYWORDS))
        ctk.CTkSwitch(B, text="ใช้เฉพาะไลฟ์ของเกมนี้ (เช็คจาก Game title ก่อน ถ้าไม่ได้ตั้งค่อยดูชื่อ/คำอธิบาย/แท็ก)",
                      variable=self.gf, font=F(12), progress_color=TEAL_D,
                      command=self._save_game).pack(anchor="w", padx=20)
        gr = ctk.CTkFrame(B, fg_color="transparent")
        gr.pack(fill="x", padx=20, pady=(6, 0))
        ctk.CTkLabel(gr, text="คำที่ใช้เช็ค", font=F(12), text_color=TEXT).pack(side="left")
        ctk.CTkEntry(gr, textvariable=self.gk, fg_color=CARD2, border_color=LINE, border_width=1,
                     corner_radius=3, font=F(12), height=32).pack(side="left", fill="x", expand=True, padx=8)
        self.gk.trace_add("write", lambda *_: self._save_game())
        ctk.CTkLabel(B, text="คั่นด้วยจุลภาค ไม่สนตัวพิมพ์เล็กใหญ่และช่องว่าง (Once Human = oncehuman = #OnceHuman)",
                     font=F(11), text_color=MUTED, anchor="w").pack(fill="x", padx=20, pady=(4, 0))

        self.section("ลิงก์ฟอร์มจาก Discord (ไม่บังคับ)")
        g = ctk.CTkFrame(B, fg_color="transparent")
        g.pack(fill="x", padx=20)
        g.grid_columnconfigure(1, weight=1)
        self.dc_token = tk.StringVar(value=st.get("discord_bot_token", ""))
        self.dc_chan = tk.StringVar(value=st.get("discord_channel", ""))
        for i, (lab, var, show) in enumerate((("Bot token", self.dc_token, "•"), ("Channel ID", self.dc_chan, ""))):
            ctk.CTkLabel(g, text=lab, font=F(12), text_color=MUTED, width=90, anchor="w").grid(row=i, column=0, sticky="w", pady=3)
            ctk.CTkEntry(g, textvariable=var, show=show, height=32, corner_radius=3, fg_color=CARD2,
                         border_color=LINE, font=F(11)).grid(row=i, column=1, sticky="ew", pady=3)
        r3 = ctk.CTkFrame(B, fg_color="transparent")
        r3.pack(fill="x", padx=20, pady=(4, 0))
        self.dc_lbl = ctk.CTkLabel(r3, text="", font=F(11), text_color=MUTED, anchor="w")
        self.dc_lbl.pack(side="left", fill="x", expand=True)
        _btn(r3, "บันทึก/ทดสอบ", self._dc_test, width=120, height=32).pack(side="right")
        link = ctk.CTkLabel(B, text="วิธีตั้งค่า: กด Follow ห้อง announcements ไปที่เซิร์ฟเวอร์ของคุณ แล้วเพิ่มบอทของคุณเอง",
                            font=F(11, "bold"), text_color=TEAL, cursor="hand2", anchor="w")
        link.pack(fill="x", padx=20, pady=(6, 10))
        link.bind("<Button-1>", lambda e: webbrowser.open(f"https://github.com/{updater.REPO}#discord"))
        self._refresh_yt()

    def _refresh_yt(self):
        y = self.app.youtube()
        try:
            ok = bool(y and y.logged_in())
        except Exception:
            ok = False
        if ok:
            self.yt_lbl.configure(text="YouTube API: ล็อกอินแล้ว", text_color=TEAL)
            self.yt_btn.configure(text="ออกจากระบบ", command=self._yt_logout)
        else:
            self.yt_lbl.configure(text="YouTube API: ยังไม่ได้ล็อกอิน", text_color=TEXT)
            self.yt_btn.configure(text="ล็อกอิน YouTube API", command=self._yt_login)

    def _yt_login(self):
        y = self.app.youtube()
        if not y:
            messagebox.showinfo("YouTube", "เลือกไฟล์ client_secret.json ในหัวข้อ Google Drive ก่อนครับ", parent=self)
            return
        self.yt_lbl.configure(text="รอล็อกอินในเบราว์เซอร์…")

        def work():
            try:
                y._services()
                self.after(0, self._refresh_yt)
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: (self._refresh_yt(), messagebox.showerror("YouTube", msg, parent=self)))
        threading.Thread(target=work, daemon=True).start()

    def _yt_logout(self):
        y = self.app.youtube()
        if y:
            y.logout()
        self._refresh_yt()

    def _save_auto(self):
        self.app.settings["autopilot"] = self.auto_run.get()
        if self.auto_run.get():
            self.app.mark_current_period_done()
        self.app.remember()
        if self.auto_run.get() and not self.app.settings.get("rounds_parent"):
            messagebox.showinfo("Autopilot", "บอกตำแหน่งที่จะสร้างโฟลเดอร์รอบด้วยครับ\n"
                                             "(กด รอบใหม่… สร้างรอบสักครั้ง โปรแกรมจะจำตำแหน่งไว้)", parent=self)

    def _save_startup(self):
        ok = self.app.set_startup(self.startup.get())
        if not ok:
            self.startup.set(False)
            messagebox.showwarning("Startup", "ตั้งให้เปิดพร้อม Windows ไม่ได้", parent=self)

    def _dc_test(self):
        import discord_link
        tok, ch = self.dc_token.get().strip(), self.dc_chan.get().strip()
        self.app.settings.update(discord_bot_token=tok, discord_channel=ch)
        self.app.remember()
        if not tok or not ch:
            self.dc_lbl.configure(text="บันทึกแล้ว (ว่างไว้ = ไม่ใช้)", text_color=MUTED)
            return
        self.dc_lbl.configure(text="กำลังอ่านห้อง…", text_color=MUTED)

        def work():
            try:
                link, ts = discord_link.fetch_from_channel(tok, ch)
                txt = f"เจอลิงก์ล่าสุด: {link}" if link else "อ่านห้องได้ แต่ยังไม่เจอลิงก์ YouTube Stream Form"
                self.after(0, lambda: self.dc_lbl.configure(text=txt, text_color=TEAL if link else MUTED))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: self.dc_lbl.configure(text=msg[:90], text_color=PINK))
        threading.Thread(target=work, daemon=True).start()

    # hotkey recording
    def _record(self):
        self.hk_lbl.configure(text="กดปุ่มที่ต้องการ…", text_color=PINK)
        self.app.hotkey.stop()
        self.bind("<KeyPress>", self._got_key)
        self.focus_force()

    def _got_key(self, e):
        if e.keysym == "Escape":
            combo = self.app.settings.get("hotkey", self.app.DEFAULT_HOTKEY)
        else:
            combo = snip.combo_from_event(e)
            if not combo:
                return
        self.unbind("<KeyPress>")
        self.app.set_hotkey(combo)
        self.hk_lbl.configure(text=snip.pretty(combo), text_color=TEXT)

    def _save_game(self):
        self.app.settings.update(game_filter=self.gf.get(),
                                 game_keywords=self.gk.get().strip() or core.DEFAULT_GAME_KEYWORDS)
        self.app.remember()

    def _save_toggles(self):
        self.app.settings.update(check_updates=self.chk_upd.get(), drive_share=self.share.get(),
                                 drive_auto=self.auto_up.get())
        self.app.remember()

    # drive
    def _refresh_drive(self):
        cf = self.app.client_file()
        self.client_lbl.configure(text=("ไฟล์ client: พร้อมใช้" if cf else "ยังไม่ได้เลือกไฟล์ client_secret.json"),
                                  text_color=TEAL if cf else PINK)
        d = self.app.drive()
        if d and d.logged_in():
            self.login_lbl.configure(text="ล็อกอินแล้ว")
            self.login_btn.configure(text="ออกจากระบบ", command=self._logout)

            def who():
                mail = d.account_email()
                if mail:
                    self.after(0, lambda: self.login_lbl.configure(text=f"ล็อกอินแล้ว: {mail}"))
            threading.Thread(target=who, daemon=True).start()
        else:
            self.login_lbl.configure(text="ยังไม่ได้ล็อกอิน")
            self.login_btn.configure(text="ล็อกอิน Google", command=self._login)

    def _save_parent(self):
        import gdrive
        text = self.parent_link.get().strip()
        fid = gdrive.parse_folder_id(text)
        if text and not fid:
            self.parent_lbl.configure(text="ลิงก์ไม่ถูกต้อง ต้องเป็นลิงก์โฟลเดอร์ …/drive/folders/…", text_color=PINK)
            return
        self.app.settings["drive_parent"] = text
        self.app.remember()
        if not fid:
            self.parent_lbl.configure(text="ว่างไว้ = สร้างไว้ที่ My Drive", text_color=MUTED)
            return
        d = self.app.drive()
        if not d:
            self.parent_lbl.configure(text="บันทึกแล้ว (ตั้งค่า client_secret และล็อกอินก่อนจึงตรวจได้)", text_color=MUTED)
            return
        self.parent_lbl.configure(text="กำลังตรวจโฟลเดอร์… (ถ้าเบราว์เซอร์เปิดขึ้นมา ให้อนุญาตสิทธิ์ Drive)", text_color=MUTED)

        def work():
            try:
                name = d.folder_name(fid)
                self.after(0, lambda: self.parent_lbl.configure(
                    text=f"ปลายทาง: {name}  (โฟลเดอร์รอบจะถูกสร้างไว้ข้างในนี้)", text_color=TEAL))
                self.after(0, self._refresh_drive)
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: self.parent_lbl.configure(text=f"เปิดโฟลเดอร์ไม่ได้: {msg[:90]}",
                                                                text_color=PINK))
        threading.Thread(target=work, daemon=True).start()

    def _pick_client(self):
        f = filedialog.askopenfilename(parent=self, title="เลือกไฟล์ OAuth client (Desktop app)",
                                       filetypes=[("JSON", "*.json")])
        if f and self.app.set_client_file(f):
            self._refresh_drive()

    def _login(self):
        d = self.app.drive()
        if not d:
            messagebox.showinfo("Google Drive", "เลือกไฟล์ client_secret.json ก่อนครับ", parent=self)
            return
        self.login_lbl.configure(text="รอล็อกอินในเบราว์เซอร์…")

        def work():
            try:
                d.login()
                self.after(0, self._refresh_drive)
            except Exception as e:
                self.after(0, lambda: (self.login_lbl.configure(text="ล็อกอินไม่สำเร็จ"),
                                       messagebox.showerror("Google Drive", str(e), parent=self)))
        threading.Thread(target=work, daemon=True).start()

    def _logout(self):
        d = self.app.drive()
        if d:
            d.logout()
        self._refresh_drive()


# ---------------------------------------------------------------- update prompt
class UpdateDialog(_Dialog):
    def __init__(self, app, info):
        super().__init__(app, "มีเวอร์ชันใหม่", "520x420")
        self.app, self.info = app, info
        ctk.CTkLabel(self, text=f"เวอร์ชัน {info['version']} พร้อมให้อัปเดต", font=F(17, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=20, pady=(20, 2))
        ctk.CTkLabel(self, text=f"ตอนนี้ใช้ {updater.APP_VERSION}", font=F(11),
                     text_color=MUTED, anchor="w").pack(fill="x", padx=20)
        box = ctk.CTkTextbox(self, height=180, fg_color=CARD, border_color=LINE, border_width=1,
                             corner_radius=3, font=F(12))
        box.pack(fill="both", expand=True, padx=20, pady=12)
        box.insert("1.0", info.get("notes") or "(ไม่มีรายละเอียด)")
        box.configure(state="disabled")
        self.bar = ctk.CTkProgressBar(self, height=4, corner_radius=0, progress_color=PINK, fg_color=CARD2)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=20)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=16)
        self.go = _btn(foot, "อัปเดตเลย", self._update, "teal", width=120)
        self.go.pack(side="right")
        _btn(foot, "ไว้ทีหลัง", self.destroy, width=90).pack(side="right", padx=8)
        _btn(foot, "ข้ามเวอร์ชันนี้", self._skip, width=110).pack(side="left")

    def _skip(self):
        self.app.settings["skip_version"] = self.info["version"]
        self.app.remember()
        self.destroy()

    def _update(self):
        if not updater.is_frozen() or not self.info.get("url"):
            webbrowser.open(self.info["page"])  # running from source: open the release page
            self.destroy()
            return
        self.go.configure(state="disabled", text="กำลังโหลด…")

        def work():
            try:
                new_dir = updater.download_and_stage(
                    self.info["url"], progress=lambda p: self.after(0, self.bar.set, p))
                updater.apply_and_restart(new_dir)
                self.after(0, self.app.destroy)
            except Exception as e:
                self.after(0, lambda: (messagebox.showerror("อัปเดตไม่สำเร็จ", str(e), parent=self),
                                       self.go.configure(state="normal", text="อัปเดตเลย")))
        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- google form
class FormDialog(_Dialog):
    """Preset + values for the monthly YouTube stream submission form."""

    def __init__(self, app, lives, region, max_hours):
        super().__init__(app, "กรอก Google Form", "620x760")
        import formfill
        self.ff, self.app, self.lives, self.region = formfill, app, lives, region
        st = app.settings

        self.section("ลิงก์ Google Form ของรอบนี้ (ส่งไปแล้ว = ใส่ลิงก์ Edit your response)")
        self.url = tk.StringVar(value=app.drive_info.get("form_url", ""))
        ur = ctk.CTkFrame(self, fg_color="transparent")
        ur.pack(fill="x", padx=20)
        ctk.CTkEntry(ur, textvariable=self.url, height=36, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(12)).pack(side="left", fill="x", expand=True)
        _btn(ur, "ดึงจาก Discord", self._from_discord, width=120).pack(side="left", padx=(6, 0))

        self.section("Preset (จำไว้ใช้ทุกรอบ)")
        g = ctk.CTkFrame(self, fg_color="transparent")
        g.pack(fill="x", padx=20)
        g.grid_columnconfigure(1, weight=1)
        self.discord = tk.StringVar(value=st.get("discord", ""))
        perm_labels = list(formfill.PERM_CHOICES.values())
        self.perm = tk.StringVar(value=formfill.PERM_CHOICES.get(st.get("perm", "yes"), perm_labels[0]))
        rows = (("Discord username", ctk.CTkEntry(g, textvariable=self.discord, height=34, corner_radius=3,
                                                  fg_color=CARD2, border_color=LINE, font=F(12))),
                ("Perm Items", ctk.CTkOptionMenu(g, variable=self.perm, values=perm_labels, height=34,
                                                 corner_radius=3, fg_color=CARD2, button_color=CARD2,
                                                 button_hover_color=LINE, dropdown_fg_color=CARD2, font=F(12))),
                ("Region", ctk.CTkLabel(g, text=region, font=F(12, "bold"), text_color=TEXT, anchor="w")))
        for i, (lab, w) in enumerate(rows):
            ctk.CTkLabel(g, text=lab, font=F(12), text_color=MUTED, anchor="w", width=130).grid(row=i, column=0, sticky="w", pady=3)
            w.grid(row=i, column=1, sticky="ew", pady=3)

        self.section("ข้อมูลที่จะกรอก (แก้ได้)")
        nos = ", ".join(f"#{l['no']}" for l in lives)
        ctk.CTkLabel(self, text=f"ใช้ไลฟ์ {nos}  ({len(lives)} ไลฟ์ ชุดที่ค่าเฉลี่ยสูงสุดตามเงื่อนไข)",
                     font=F(11), text_color=MUTED, anchor="w").pack(fill="x", padx=20)
        ans = formfill.build_answers(lives, app.drive_info.get("link", ""), "", region, "yes", max_hours)
        v = ctk.CTkFrame(self, fg_color="transparent")
        v.pack(fill="x", padx=20, pady=(6, 0))
        v.grid_columnconfigure(1, weight=1)
        self.shots = tk.StringVar(value=ans["screenshots"])
        self.avg = tk.StringVar(value=ans["avg"])
        self.dur = tk.StringVar(value=ans["duration"])
        sr = ctk.CTkFrame(v, fg_color="transparent")
        ctk.CTkEntry(sr, textvariable=self.shots, height=34, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(11), placeholder_text="ยังไม่ได้อัปขึ้น Drive").pack(side="left", fill="x", expand=True)
        _btn(sr, "อัปขึ้น Drive", self._drive, width=100, height=34).pack(side="left", padx=(6, 0))
        for i, (lab, w) in enumerate((
                ("ลิงก์ภาพ (Drive)", sr),
                ("Average CCV", ctk.CTkEntry(v, textvariable=self.avg, height=34, corner_radius=3, fg_color=CARD2,
                                             border_color=LINE, font=M(13), width=120)),
                ("ชั่วโมงรวม", ctk.CTkEntry(v, textvariable=self.dur, height=34, corner_radius=3, fg_color=CARD2,
                                            border_color=LINE, font=M(13), width=120)))):
            ctk.CTkLabel(v, text=lab, font=F(12), text_color=MUTED, anchor="w", width=130).grid(row=i, column=0, sticky="w", pady=3)
            w.grid(row=i, column=1, sticky="ew" if i == 0 else "w", pady=3)
        ctk.CTkLabel(self, text="ลิงก์ไลฟ์ (บรรทัดละ 1 ลิงก์)", font=F(12), text_color=MUTED,
                     anchor="w").pack(fill="x", padx=20, pady=(8, 2))
        self.links = ctk.CTkTextbox(self, height=110, fg_color=CARD2, border_color=LINE, border_width=1,
                                    corner_radius=3, font=M(11, "normal"))
        self.links.pack(fill="x", padx=20)
        self.links.insert("1.0", ans["links"])
        self.check = ctk.CTkLabel(self, text="กำลังตรวจลิงก์ YouTube…", font=F(11), text_color=MUTED, anchor="w")
        self.check.pack(fill="x", padx=20, pady=(4, 0))

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=18, side="bottom")
        self.go = _btn(foot, "เปิดฟอร์มและกรอกให้", self._open, "teal", width=200)
        self.go.pack(side="right")
        _btn(foot, "ตั้ง Bookmark (ครั้งแรก)", self._bookmark_help, width=170).pack(side="left")
        ctk.CTkLabel(self, text="โปรแกรมกรอกให้ครบ แล้วคุณตรวจและกด Submit ในฟอร์มเอง",
                     font=F(11), text_color=MUTED).pack(side="bottom", anchor="e", padx=20)
        threading.Thread(target=self._verify_ids, daemon=True).start()

    def _verify_ids(self):
        bad, fixed = [], []
        for l in self.lives:
            vid = l.get("video_id") or ""
            new, ok = self.ff.resolve_video_id(vid)
            if ok and new != vid:
                l["video_id"] = new
                fixed.append(f"#{l['no']}")
            if not ok:
                bad.append(f"#{l['no']}")

        def ui():
            if not self.winfo_exists():
                return
            self.links.delete("1.0", "end")
            self.links.insert("1.0", "\n".join(f"https://www.youtube.com/watch?v={l['video_id']}"
                                               for l in self.lives if l.get("video_id")))
            msg = []
            if fixed:
                msg.append("แก้ Video ID ที่ OCR อ่านผิดแล้ว: " + ", ".join(fixed))
                self.app.save_cache()
                self.app.refresh()
            if bad:
                msg.append("ตรวจไม่ผ่าน (ไม่มี ID หรือเปิดไม่ได้): " + ", ".join(bad) + " ใส่ลิงก์เองในกล่องด้านบน")
            self.check.configure(text="   ".join(msg) or f"ลิงก์ YouTube ถูกต้องครบ {len(self.lives)} ลิงก์",
                                 text_color=PINK if bad else TEAL)
        self.after(0, ui)

    def _from_discord(self):
        import discord_link
        tok, ch = self.app.settings.get("discord_bot_token"), self.app.settings.get("discord_channel")
        if tok and ch:
            def work():
                try:
                    link, _ = discord_link.fetch_from_channel(tok, ch)
                    self.after(0, lambda: self.url.set(link) if link else messagebox.showinfo(
                        "Discord", "ยังไม่เจอลิงก์ YouTube Stream Form ในห้องนี้", parent=self))
                except Exception as e:
                    msg = str(e)
                    self.after(0, lambda: messagebox.showerror("Discord", msg, parent=self))
            threading.Thread(target=work, daemon=True).start()
            return
        d = ctk.CTkInputDialog(title="วางประกาศจาก Discord",
                               text="ก๊อปข้อความประกาศทั้งโพสต์จาก Discord มาวางที่นี่\n"
                                    "โปรแกรมจะหยิบลิงก์ YouTube Stream Form ให้เอง")
        link = discord_link.find_youtube_form(d.get_input() or "")
        if link:
            self.url.set(link)
        else:
            messagebox.showwarning("Discord", "ไม่เจอลิงก์ YouTube Stream Form ในข้อความที่วาง", parent=self)

    def _drive(self):
        def done():
            if self.winfo_exists():
                self.shots.set(self.app.drive_info.get("link", ""))
        self.app.drive_upload(quiet=True, after=done)

    def answers(self):
        perm_key = next(k for k, v in self.ff.PERM_CHOICES.items() if v == self.perm.get())
        return {"discord": self.discord.get().strip(), "region": self.region,
                "screenshots": self.shots.get().strip(), "avg": self.avg.get().strip(),
                "links": self.links.get("1.0", "end").strip(), "duration": self.dur.get().strip(),
                "perm": perm_key}

    def _bookmark_help(self):
        self.clipboard_clear()
        self.clipboard_append(self.ff.BOOKMARKLET)
        messagebox.showinfo(
            "ตั้ง Bookmark (ทำครั้งเดียว)",
            "คัดลอกโค้ด bookmark ไว้ในคลิปบอร์ดแล้ว\n\n"
            "1. ในเบราว์เซอร์ กด Ctrl+Shift+O (หน้าจัดการ Bookmark)\n"
            "2. กด ⋮ → Add new bookmark\n"
            "3. Name: CCV กรอกฟอร์ม\n"
            "4. URL: กด Ctrl+V วางโค้ดที่คัดลอกไว้ แล้ว Save\n"
            "5. เปิด Bookmarks bar ไว้ (Ctrl+Shift+B)\n\n"
            "ใช้ตอนฟอร์มต้องล็อกอิน Google: เปิดฟอร์ม แล้วกด bookmark นี้ ฟอร์มจะถูกกรอกให้ทันที\n"
            "หน้าแก้ไขคำตอบ (Edit your response) ก็ใช้ได้ ครั้งแรกเบราว์เซอร์อาจถามเรื่องป๊อปอัป ให้กดอนุญาต\n\n"
            "ถ้าเคยตั้ง bookmark นี้ไว้แล้ว ให้คลิกขวาที่ bookmark → Edit แล้ววางโค้ดใหม่ทับช่อง URL",
            parent=self)

    def _open(self):
        url = self.url.get().strip()
        if not url.startswith("https://"):
            import discord_link
            found = discord_link.find_youtube_form(url)  # whole announcement pasted into the box
            if found:
                url = found
                self.url.set(url)
        if not url.startswith("https://docs.google.com/forms/") and not url.startswith("https://forms.gle/"):
            messagebox.showwarning("Google Form", "ใส่ลิงก์ Google Form ก่อนครับ", parent=self)
            return
        ans = self.answers()
        if not ans["discord"]:
            messagebox.showwarning("Google Form", "ใส่ Discord username ก่อนครับ", parent=self)
            return
        perm_key = ans["perm"]
        self.app.settings.update(discord=ans["discord"], perm=perm_key)
        self.app.drive_info["form_url"] = url
        self.app.save_cache()
        self.app.remember()
        self.app.form_answers = ans
        self.go.configure(state="disabled", text="กำลังเปิดฟอร์ม…")

        def work():
            real = url
            if "forms.gle" in url:  # follow the short link
                try:
                    import urllib.request
                    with urllib.request.urlopen(urllib.request.Request(url, headers=self.ff.UA), timeout=10) as r:
                        real = r.geturl()
                except Exception:
                    pass
            qs = self.ff.fetch_questions(real)
            self.after(0, lambda: self._opened(real, qs, ans))
        threading.Thread(target=work, daemon=True).start()

    def _opened(self, url, qs, ans):
        self.go.configure(state="normal", text="เปิดฟอร์มและกรอกให้")
        if qs:  # public form: fill straight away
            params, missed = self.ff.match(qs, ans)
            webbrowser.open(self.ff.prefill_url(url, params))
            self.app.form_filled(len(params), missed)
            return
        if not self.app.start_bridge():
            messagebox.showerror("Google Form", f"เปิดพอร์ต {self.ff.PORT} ไม่ได้ (มีโปรแกรมอื่นใช้อยู่)", parent=self)
            return
        webbrowser.open(url)
        messagebox.showinfo("Google Form",
                            "ฟอร์มนี้ต้องล็อกอิน Google โปรแกรมเลยอ่านคำถามเองไม่ได้\n\n"
                            "ในหน้าฟอร์มที่เปิดขึ้นมา กด bookmark  “CCV กรอกฟอร์ม”\n"
                            "ฟอร์มจะโหลดใหม่พร้อมคำตอบครบ ตรวจแล้วกด Submit ได้เลย\n\n"
                            "(ถ้ายังไม่มี bookmark กดปุ่ม ตั้ง Bookmark (ครั้งแรก) ก่อน)", parent=self)
