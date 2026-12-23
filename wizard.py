"""First-run setup wizard: walks a new user through everything, does what it can by itself."""
import json
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import ccv_core as core
import dialogs
import guide
import snip
from theme import BG, CARD, CARD2, F, GREEN, LINE, M, MUTED, PINK, PINK_D, TEAL, TEAL_D, TEXT

REGIONS = ["SEA", "Ⅰ (EN/DE/FR)", "Ⅱ (ES/PT/IT/RU)"]
GC = "https://console.cloud.google.com"
LINKS = {
    "project": f"{GC}/projectcreate",
    "drive": f"{GC}/apis/library/drive.googleapis.com",
    "youtube": f"{GC}/apis/library/youtube.googleapis.com",
    "analytics": f"{GC}/apis/library/youtubeanalytics.googleapis.com",
    "branding": f"{GC}/auth/branding",
    "audience": f"{GC}/auth/audience",
    "client": f"{GC}/auth/clients/create",
}


def _btn(parent, text, cmd, kind="ghost", **kw):
    style = {"ghost": dict(fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT),
             "pink": dict(fg_color=PINK, hover_color=PINK_D, text_color=TEXT),
             "teal": dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG),
             "link": dict(fg_color="transparent", hover_color=CARD2, border_width=1, border_color=TEAL_D,
                          text_color=TEAL)}[kind]
    kw.setdefault("height", 32)
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3,
                         font=F(12, "normal" if kind == "ghost" else "bold"), **style, **kw)


def find_client_secret():
    """Newest client_secret*.json in Downloads (where Google Cloud saves it)."""
    cands = []
    for d in (Path.home() / "Downloads", Path.home() / "ดาวน์โหลด"):
        if d.is_dir():
            cands += [p for p in d.glob("client_secret*.json") if p.is_file()]
    return max(cands, key=lambda p: p.stat().st_mtime) if cands else None


class SetupWizard(ctk.CTkToplevel):
    STEPS = ["เริ่มต้น", "แรงค์ / Region", "เรทค่าไลฟ์", "โฟลเดอร์เก็บงาน", "เชื่อม Google",
             "เบราว์เซอร์ YouTube Studio", "ข้อมูลฟอร์ม / Discord", "ปุ่มลัด / Autopilot", "เสร็จแล้ว"]

    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app, self.st = app, app.settings
        self.title("ตั้งค่าครั้งแรก • CCV Calculator")
        w, h = 900, 660
        try:
            app.update_idletasks()
            x = app.winfo_rootx() + (app.winfo_width() - w) // 2
            y = app.winfo_rooty() + max(0, (app.winfo_height() - h) // 3)
            self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            self.geometry(f"{w}x{h}")
        self.minsize(820, 600)
        self.transient(app)
        self.done = {}
        self.i = 0

        side = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0, width=220)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ctk.CTkLabel(side, text="ตั้งค่าครั้งแรก", font=F(16, "bold"), text_color=TEAL).pack(anchor="w", padx=18, pady=(20, 12))
        self.side_lbls = []
        for n, s in enumerate(self.STEPS):
            lb = ctk.CTkLabel(side, text=f"  {n + 1:02d}  {s}", font=F(12), text_color=MUTED, anchor="w")
            lb.pack(fill="x", padx=10, pady=1)
            self.side_lbls.append(lb)

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        foot = ctk.CTkFrame(right, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=20, pady=14)
        self.back_b = _btn(foot, "‹ ย้อนกลับ", lambda: self.go(self.i - 1), width=110)
        self.back_b.pack(side="left")
        self.next_b = _btn(foot, "ถัดไป ›", lambda: self.go(self.i + 1), "teal", width=130)
        self.next_b.pack(side="right")
        self.skip_b = _btn(foot, "ข้ามไปก่อน", lambda: self.go(self.i + 1), width=110)
        self.skip_b.pack(side="right", padx=8)
        self.page = ctk.CTkScrollableFrame(right, fg_color="transparent", scrollbar_button_color=LINE)
        self.page.pack(fill="both", expand=True, padx=8, pady=(10, 0))
        self.protocol("WM_DELETE_WINDOW", self.finish)
        self.after(80, lambda: (self.lift(), self.focus_force()))
        self.go(0)

    # ------------------------------------------------------------ helpers
    def h1(self, text, sub=None):
        ctk.CTkLabel(self.page, text=text, font=F(20, "bold"), text_color=TEXT, anchor="w").pack(fill="x", padx=14, pady=(8, 2))
        if sub:
            ctk.CTkLabel(self.page, text=sub, font=F(12), text_color=MUTED, anchor="w", justify="left",
                         wraplength=600).pack(fill="x", padx=14, pady=(0, 10))

    def para(self, text, color=MUTED, size=12):
        ctk.CTkLabel(self.page, text=text, font=F(size), text_color=color, anchor="w", justify="left",
                     wraplength=600).pack(fill="x", padx=14, pady=2)

    def status_row(self, parent=None):
        lb = ctk.CTkLabel(parent or self.page, text="", font=F(12, "bold"), anchor="w", justify="left",
                          wraplength=600)
        lb.pack(fill="x", padx=14, pady=(4, 2))
        return lb

    def step_box(self, num, title, desc, buttons=()):
        box = ctk.CTkFrame(self.page, fg_color=CARD2, corner_radius=3, border_width=1, border_color=LINE)
        box.pack(fill="x", padx=14, pady=4)
        top = ctk.CTkFrame(box, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(top, text=f"{num}", font=M(13), text_color=TEAL, width=26).pack(side="left")
        ctk.CTkLabel(top, text=title, font=F(13, "bold"), text_color=TEXT, anchor="w").pack(side="left")
        for t, cmd in reversed(list(buttons)):
            _btn(top, t, cmd, "link", width=120, height=28).pack(side="right", padx=(6, 0))
        ctk.CTkLabel(box, text=desc, font=F(11), text_color=MUTED, anchor="w", justify="left",
                     wraplength=560).pack(fill="x", padx=(40, 12), pady=(2, 8))
        return box

    def bg(self, work, done):
        def run():
            try:
                res = work()
            except Exception as e:
                res = e
            self.after(0, lambda: self.winfo_exists() and done(res))
        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------ navigation
    def go(self, i):
        if i < 0:
            return
        leave = getattr(self, f"leave_{self.i}", None)
        if leave and i > self.i and leave() is False:
            return
        if i >= len(self.STEPS):
            return self.finish()
        self.i = i
        for w in self.page.winfo_children():
            w.destroy()
        for n, lb in enumerate(self.side_lbls):
            mark = "✓" if self.done.get(n) else " "
            lb.configure(text=f"{mark} {n + 1:02d}  {self.STEPS[n]}",
                         text_color=TEAL if n == i else (GREEN if self.done.get(n) else MUTED),
                         font=F(12, "bold" if n == i else "normal"))
        self.back_b.configure(state="normal" if i > 0 else "disabled")
        last = i == len(self.STEPS) - 1
        self.next_b.configure(text="เริ่มใช้งาน" if last else "ถัดไป ›")
        self.skip_b.pack_forget() if last or i == 0 else self.skip_b.pack(side="right", padx=8)
        getattr(self, f"page_{i}")()
        self.page._parent_canvas.yview_moveto(0)

    def finish(self):
        self.st["setup_done"] = True
        self.app.remember()
        self.destroy()

    # ------------------------------------------------------------ 0 welcome
    def page_0(self):
        self.h1("ยินดีต้อนรับ", "ตัวช่วยนี้จะพาตั้งค่าทุกอย่างทีละขั้น ใช้เวลาประมาณ 15–20 นาที "
                "ขั้นไหนยังไม่พร้อม กด \"ข้ามไปก่อน\" แล้วกลับมาทำทีหลังได้ที่ ตั้งค่า → ตัวช่วยตั้งค่า")
        self.para("สิ่งที่ควรมีก่อนเริ่ม", TEXT, 13)
        for t in ("• เอกสาร Creator Program (เรทค่าไลฟ์) ที่ทีมงานให้มา",
                  "• บัญชี Google ที่เป็นเจ้าของช่อง YouTube",
                  "• Brave, Chrome หรือ Edge อย่างใดอย่างหนึ่ง"):
            self.para(t)
        self.para("")
        self.para("โปรแกรมเช็กให้แล้ว", TEXT, 13)
        import studio_capture
        found = [n for k, n in studio_capture.BROWSERS.items() if studio_capture.find_browser(k)]
        self.para(("✓ เจอเบราว์เซอร์: " + ", ".join(found)) if found else "✗ ไม่เจอ Brave / Chrome / Edge (ต้องติดตั้งก่อนใช้แคปอัตโนมัติ)",
                  GREEN if found else PINK)
        if found and self.st.get("studio_browser") not in studio_capture.BROWSERS:
            key = next(k for k, n in studio_capture.BROWSERS.items() if n == found[0])
            self.st["studio_browser"] = key
        hk = self.app.hotkey
        self.para(f"✓ ปุ่มลัดแคปภาพ {snip.pretty(hk.combo)} ใช้ได้" if not hk.error else f"✗ {hk.error}",
                  GREEN if not hk.error else PINK)
        self.done[0] = True

    # ------------------------------------------------------------ 1 rank / region
    def page_1(self):
        self.h1("แรงค์และ Region ของคุณ", "ดูได้จากเอกสารหรือห้อง Discord ของ Creator Program")
        self.para("แรงค์", TEXT, 13)
        ctk.CTkSegmentedButton(self.page, values=["Bronze", "Silver", "Gold"], variable=self.app.rank, height=36,
                               corner_radius=3, font=F(13, "bold"), selected_color=PINK,
                               selected_hover_color=PINK_D, unselected_color=CARD2,
                               fg_color=CARD2).pack(anchor="w", padx=14, pady=(2, 10))
        self.para("Region", TEXT, 13)
        regs = REGIONS + [r for r in core.regions() if r not in REGIONS]
        if self.app.region.get() not in regs:
            self.app.region.set("SEA")
        ctk.CTkSegmentedButton(self.page, values=regs, variable=self.app.region, height=36, corner_radius=3,
                               font=F(13), selected_color=TEAL_D, selected_hover_color=TEAL_D,
                               unselected_color=CARD2, fg_color=CARD2).pack(anchor="w", padx=14, pady=2)
        self.para("ค่าไลฟ์รายเดือน (Monthly Regular Task) มีเฉพาะ Gold แรงค์อื่นโปรแกรมจะแสดงเกณฑ์ขึ้นแรงค์แทน")

    def leave_1(self):
        self.done[1] = True
        self.app.remember()
        self.app._on_rank_region()

    # ------------------------------------------------------------ 2 rates
    def page_2(self):
        region = self.app.region.get()
        self.h1(f"เรทค่าไลฟ์ ({region})",
                "กรอกจากตาราง \"Twitch & YouTube Livestream Rewards\" ในเอกสาร Creator Program "
                "แต่ละแถวคือ ACV ขั้นต่ำของเรทนั้น เงินต่อชั่วโมง และ Crystgin เรียงจากน้อยไปมาก")
        tiers = [list(t) for t in core.CFG["regions"].get(region, {}).get("live_tiers", [])
                 if any(t)] or [[0, 0, 0], [20, 0, 0]]
        head = ctk.CTkFrame(self.page, fg_color="transparent")
        head.pack(fill="x", padx=14)
        for t, wd in (("ACV ตั้งแต่", 120), ("เงิน / ชม.", 120), ("Crystgin", 120)):
            ctk.CTkLabel(head, text=t, font=F(11), text_color=MUTED, width=wd, anchor="w").pack(side="left", padx=4)
        self.rows_f = ctk.CTkFrame(self.page, fg_color="transparent")
        self.rows_f.pack(fill="x", padx=14)
        self.rows = []
        for t in tiers:
            self._add_row(t)
        bar = ctk.CTkFrame(self.page, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=6)
        _btn(bar, "+ เพิ่มแถว", lambda: self._add_row([0, 0, 0]), width=110).pack(side="left")
        _btn(bar, "นำเข้าไฟล์เรท…", self._import_rules, width=130).pack(side="left", padx=8)
        self.para("")
        self.para("เงื่อนไขของงานรายเดือน", TEXT, 13)
        g = ctk.CTkFrame(self.page, fg_color="transparent")
        g.pack(anchor="w", padx=14)
        d = {**core.default_rules(), **self.app.rules()}
        known = core.has_rates()  # new users: leave blank, fill from the document
        self.r_lives = tk.StringVar(value=str(d["min_lives"]) if known else "")
        self.r_min = tk.StringVar(value=f"{d['min_hours']:g}" if known else "")
        self.r_max = tk.StringVar(value=f"{d['max_hours']:g}" if known else "")
        for lab, var in (("ไลฟ์อย่างน้อย (วัน)", self.r_lives), ("ชั่วโมงอย่างน้อย", self.r_min), ("ชั่วโมงสูงสุดที่นับ", self.r_max)):
            ctk.CTkLabel(g, text=lab, font=F(12), text_color=MUTED).pack(side="left", padx=(0, 4))
            ctk.CTkEntry(g, textvariable=var, width=56, height=32, corner_radius=3, fg_color=CARD2,
                         border_color=LINE, justify="center", font=M(13)).pack(side="left", padx=(0, 14))
        self.para("ดูในเอกสาร: จำนวนวันที่ต้องไลฟ์ขั้นต่ำ และช่วงชั่วโมงไลฟ์ที่นับ (เว้นว่างได้ถ้าไม่มี)")
        self.rate_status = self.status_row()

    def _add_row(self, vals):
        r = ctk.CTkFrame(self.rows_f, fg_color="transparent")
        r.pack(fill="x", pady=2)
        vs = []
        for v in vals:
            var = tk.StringVar(value=f"{v:g}" if isinstance(v, (int, float)) else str(v))
            ctk.CTkEntry(r, textvariable=var, width=120, height=32, corner_radius=3, fg_color=CARD2,
                         border_color=LINE, justify="center", font=M(13)).pack(side="left", padx=4)
            vs.append(var)
        entry = (r, vs)
        ctk.CTkButton(r, text="✕", width=32, height=32, corner_radius=3, fg_color="transparent",
                      hover_color="#3A1A26", text_color=MUTED,
                      command=lambda: (r.destroy(), self.rows.remove(entry))).pack(side="left", padx=4)
        self.rows.append(entry)

    def _import_rules(self):
        f = filedialog.askopenfilename(parent=self, title="เลือกไฟล์เรท ccv_rules.json", filetypes=[("JSON", "*.json")])
        if f and core.load_rules(f):
            dst = core.user_rules_path()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(Path(f).read_text(encoding="utf-8"), encoding="utf-8")
            core.load_rules(dst)
            self.st["rules_file"] = str(dst)
            self.app.reload_rules_ui()
            self.go(2)

    def leave_2(self):
        tiers = []
        try:
            for _, vs in self.rows:
                a, b, c = (float(v.get() or 0) for v in vs)
                tiers.append([int(a) if a.is_integer() else a, int(b) if b.is_integer() else b, int(c)])
            lives = int(float(self.r_lives.get() or 1))
            mn, mx = float(self.r_min.get() or 0), float(self.r_max.get() or 999)
        except ValueError:
            self.rate_status.configure(text="ใส่ได้เฉพาะตัวเลขครับ", text_color=PINK)
            return False
        tiers.sort(key=lambda t: t[0])
        if not any(t[1] for t in tiers):
            return True  # nothing filled yet: allow skipping
        cfg = json.loads(json.dumps({k: v for k, v in core.CFG.items()}))
        cfg.setdefault("regions", {})
        cfg["regions"][self.app.region.get()] = {"live_tiers": tiers}
        cfg["regions"] = {k: v for k, v in cfg["regions"].items() if any(any(t[1:]) for t in v.get("live_tiers", []))}
        cfg["defaults"] = {"min_lives": lives, "min_hours": mn, "max_hours": mx}
        cfg.setdefault("ranks", ["Bronze", "Silver", "Gold"])
        cfg.setdefault("live_reward_ranks", ["Gold"])
        dst = core.user_rules_path()
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        core.load_rules(dst)
        self.st["rules_file"] = str(dst)
        self.st["rules"] = {"min_lives": lives, "min_hours": mn, "max_hours": mx}
        self.app.reload_rules_ui()
        self.done[2] = True
        return True

    # ------------------------------------------------------------ 3 folder
    def page_3(self):
        self.h1("โฟลเดอร์เก็บงาน", "ภาพแคปของแต่ละเดือนจะแยกเป็นโฟลเดอร์รอบ (วันที่ 11 ถึง 10 ของเดือนถัดไป) "
                "ไว้ในโฟลเดอร์นี้ โปรแกรมสร้างโฟลเดอร์รอบให้เอง")
        default = self.st.get("rounds_parent") or str(Path.home() / "Documents" / "OH CCV")
        self.parent_var = tk.StringVar(value=default)
        r = ctk.CTkFrame(self.page, fg_color="transparent")
        r.pack(fill="x", padx=14, pady=4)
        ctk.CTkEntry(r, textvariable=self.parent_var, height=36, corner_radius=3, fg_color=CARD2,
                     border_color=LINE, font=F(12)).pack(side="left", fill="x", expand=True)
        _btn(r, "เลือก…", self._pick_parent, width=90, height=36).pack(side="left", padx=(8, 0))
        s, e = dialogs.current_period()
        self.para(f"รอบปัจจุบัน: {dialogs.round_name(s, e)} จะถูกสร้างและเปิดให้เมื่อกด ถัดไป")
        if self.app.folder.get():
            self.para(f"ตอนนี้เปิดโฟลเดอร์อยู่แล้ว: {self.app.folder.get()} (จะไม่เปลี่ยน)", TEAL)

    def _pick_parent(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.parent_var.get())
        if d:
            self.parent_var.set(d)

    def leave_3(self):
        parent = Path(self.parent_var.get())
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror("โฟลเดอร์", str(e), parent=self)
            return False
        self.st["rounds_parent"] = str(parent)
        if not self.app.folder.get():
            s, e = dialogs.current_period()
            f = self.app.find_round_folder(parent, s, e) or parent / dialogs.round_name(s, e)
            f.mkdir(parents=True, exist_ok=True)
            self.app.open_folder(f)
        self.app.remember()
        self.done[3] = True

    # ------------------------------------------------------------ 4 google
    def page_4(self):
        self.h1("เชื่อม Google (Drive + YouTube)",
                "ทำครั้งเดียว ใช้บัญชี Google ของคุณเอง กดปุ่มทางขวาของแต่ละขั้นเพื่อเปิดหน้านั้นในเบราว์เซอร์")
        o = webbrowser.open
        g = (lambda key, t: [("ดูภาพ", lambda: guide.show(self, key, t))]) if guide.available() else (lambda key, t: [])
        self.step_box("1", "สร้างโปรเจกต์", "ตั้งชื่ออะไรก็ได้ เช่น OH CCV แล้วกด Create "
                      "(หลังสร้าง ดูมุมซ้ายบนว่าเลือกโปรเจกต์นี้อยู่)",
                      [("เปิดหน้านี้", lambda: o(LINKS["project"]))] + g("project", "ขั้น 1 · สร้างโปรเจกต์"))
        self.step_box("2", "เปิดใช้ API 3 ตัว", "เปิดทีละปุ่ม แล้วกด Enable ในแต่ละหน้า",
                      [("Drive", lambda: o(LINKS["drive"])), ("YouTube", lambda: o(LINKS["youtube"])),
                       ("Analytics", lambda: o(LINKS["analytics"]))] + g("apis", "ขั้น 2 · เปิดใช้ API"))
        self.step_box("3", "ตั้งค่าหน้าขอสิทธิ์", "กด Get started → ใส่ชื่อแอป (เช่น OH CCV) และอีเมล → "
                      "Audience เลือก External → ใส่อีเมลติดต่อ → ติ๊กยอมรับ → Create",
                      [("เปิดหน้านี้", lambda: o(LINKS["branding"]))] + g("consent", "ขั้น 3 · หน้าขอสิทธิ์"))
        self.step_box("4", "เพิ่มตัวเองเป็น Test user", "หัวข้อ Test users → Add users → ใส่อีเมลบัญชีที่เป็นเจ้าของช่อง → Save "
                      "(ถ้าอยากไม่ต้องล็อกอินใหม่ทุก 7 วัน กด Publish app ที่หน้านี้ได้)",
                      [("เปิดหน้านี้", lambda: o(LINKS["audience"]))] + g("testuser", "ขั้น 4 · Test user"))
        self.step_box("5", "สร้าง Client แล้วโหลดไฟล์", "Application type เลือก Desktop app → Create → "
                      "กด Download JSON (ไฟล์จะไปอยู่ในโฟลเดอร์ Downloads)",
                      [("เปิดหน้านี้", lambda: o(LINKS["client"]))] + g("client", "ขั้น 5 · สร้าง Client"))
        box = self.step_box("6", "ให้โปรแกรมหาไฟล์ แล้วล็อกอิน", "โปรแกรมหาไฟล์ client_secret ใน Downloads ให้เอง "
                            "แล้วกดล็อกอินครั้งเดียวได้ทั้ง Drive และ YouTube (ถ้าขึ้นหน้าเตือน unverified app ให้กด Continue)")
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=(40, 12), pady=(0, 10))
        _btn(r, "หาไฟล์ใน Downloads", self._find_secret, width=150).pack(side="left")
        _btn(r, "เลือกไฟล์เอง…", self._pick_secret, width=110).pack(side="left", padx=6)
        self.login_b = _btn(r, "ล็อกอิน Google", self._google_login, "pink", width=140)
        self.login_b.pack(side="left", padx=6)
        self.g_status = self.status_row()
        self.g_fix = None
        self._google_state()

    def _google_state(self):
        cf = self.app.client_file()
        if not cf:
            self.g_status.configure(text="ยังไม่มีไฟล์ client_secret (ทำขั้น 1–5 แล้วกด หาไฟล์ใน Downloads)", text_color=MUTED)
            return
        self.g_status.configure(text="กำลังตรวจการเชื่อมต่อ…", text_color=MUTED)
        self.bg(self._check_google, self._show_google)

    def _check_google(self):
        import ytapi
        out = {"drive": None, "yt": None}
        d = self.app.drive()
        if d and d.logged_in():
            mail = d.account_email()
            out["drive"] = (mail or "ok", None) if mail else (None, ("เชื่อม Drive ไม่ได้ (เปิด Google Drive API หรือยัง?)", LINKS["drive"]))
        y = self.app.youtube()
        if y and y.logged_in():
            out["yt"] = ytapi.check_youtube(y)
        return out

    def _show_google(self, res):
        if isinstance(res, Exception):
            self.g_status.configure(text=str(res)[:150], text_color=PINK)
            return
        if self.g_fix:
            self.g_fix.destroy()
            self.g_fix = None
        if res["drive"] is None and res["yt"] is None:
            self.g_status.configure(text="✓ มีไฟล์ client_secret แล้ว • กด ล็อกอิน Google", text_color=TEAL)
            return
        lines, fix = [], None
        for name, r in (("Drive", res["drive"]), ("YouTube", res["yt"])):
            if r is None:
                lines.append(f"✗ {name}: ยังไม่ได้ล็อกอิน")
            elif r[0]:
                lines.append(f"✓ {name}: {r[0]}")
            else:
                lines.append(f"✗ {name}: {r[1][0]}")
                fix = fix or r[1][1]
        ok = all(r and r[0] for r in (res["drive"], res["yt"]))
        self.g_status.configure(text="\n".join(lines), text_color=GREEN if ok else PINK)
        if fix:
            self.g_fix = _btn(self.page, "เปิดหน้าเปิดใช้ API ที่ขาด", lambda: webbrowser.open(fix), "link", width=220)
            self.g_fix.pack(anchor="w", padx=14, pady=4)
        self.done[4] = ok

    def _find_secret(self):
        f = find_client_secret()
        if not f:
            messagebox.showinfo("Google", "ยังไม่เจอไฟล์ client_secret…json ใน Downloads\nทำขั้นที่ 5 แล้วกด Download JSON ก่อนครับ", parent=self)
            return
        if self.app.set_client_file(str(f)):
            self.g_status.configure(text=f"✓ เจอไฟล์ {f.name} แล้ว • กด ล็อกอิน Google", text_color=TEAL)

    def _pick_secret(self):
        f = filedialog.askopenfilename(parent=self, title="เลือกไฟล์ client_secret", filetypes=[("JSON", "*.json")])
        if f and self.app.set_client_file(f):
            self.g_status.configure(text="✓ ได้ไฟล์แล้ว • กด ล็อกอิน Google", text_color=TEAL)

    def _google_login(self):
        if not self.app.client_file():
            self._find_secret()
            if not self.app.client_file():
                return
        self.login_b.configure(state="disabled", text="รอล็อกอินในเบราว์เซอร์…")
        self.bg(self.app.google_login_all,
                lambda res: (self.login_b.configure(state="normal", text="ล็อกอิน Google"),
                             self.g_status.configure(text=f"ล็อกอินไม่สำเร็จ: {res}", text_color=PINK)
                             if isinstance(res, Exception) else self._google_state()))

    # ------------------------------------------------------------ 5 studio browser
    def page_5(self):
        import studio_capture
        self.h1("เบราว์เซอร์สำหรับแคป YouTube Studio",
                "โปรแกรมจะเปิดเบราว์เซอร์แยก (ไม่ปนกับที่ใช้ประจำ) ให้คุณล็อกอิน YouTube ครั้งเดียว "
                "จากนั้นโปรแกรมใช้หน้าต่างนี้แคปภาพเอง")
        names = {k: n for k, n in studio_capture.BROWSERS.items() if studio_capture.find_browser(k)}
        if not names:
            self.para("✗ ไม่เจอ Brave / Chrome / Edge ในเครื่อง ติดตั้งก่อนแล้วเปิดตัวช่วยนี้ใหม่", PINK)
            return
        cur = self.st.get("studio_browser") if self.st.get("studio_browser") in names else next(iter(names))
        self.st["studio_browser"] = cur
        var = tk.StringVar(value=names[cur])
        ctk.CTkSegmentedButton(self.page, values=list(names.values()), variable=var, height=34, corner_radius=3,
                               font=F(12), selected_color=TEAL_D, selected_hover_color=TEAL_D,
                               unselected_color=CARD2, fg_color=CARD2,
                               command=lambda v: self.st.update(studio_browser={n: k for k, n in names.items()}[v])
                               ).pack(anchor="w", padx=14, pady=6)
        self.step_box("1", "ล็อกอิน YouTube", "กดปุ่ม → ล็อกอินบัญชีเจ้าของช่องจนเข้า YouTube Studio ได้ → ปิดหน้าต่างนั้น",
                      [("เปิดเพื่อล็อกอิน", self.app.studio_login)])
        self.step_box("2", "ตรวจภาษา", "YouTube Studio ต้องเป็นภาษาอังกฤษ (ฟอร์มกำหนด และโปรแกรมอ่านภาษาอังกฤษ) "
                      "ถ้าไม่ใช่: รูปโปรไฟล์มุมขวาบน → Language → English",
                      [("ตรวจให้", self._check_studio)])
        self.s_status = self.status_row()

    def _check_studio(self):
        self.s_status.configure(text="กำลังเปิดเบราว์เซอร์เพื่อตรวจ… (ถ้าหน้าต่างล็อกอินยังเปิดอยู่ ให้ปิดก่อน)", text_color=MUTED)
        self.bg(lambda: self.app.studio().check_studio(), self._show_studio)

    def _show_studio(self, res):
        if isinstance(res, Exception):
            self.s_status.configure(text=f"✗ {res}", text_color=PINK)
            return
        state, lang = res
        txt = {"ok": ("✓ ล็อกอินแล้ว และ Studio เป็นภาษาอังกฤษ", GREEN),
               "logged_out": ("✗ ยังไม่ได้ล็อกอิน • กด เปิดเพื่อล็อกอิน ก่อน", PINK),
               "not_english": (f"✗ Studio ยังไม่ใช่ภาษาอังกฤษ ({lang}) • เปิดเพื่อล็อกอิน แล้วเปลี่ยนเป็น English", PINK)}[state]
        self.s_status.configure(text=txt[0], text_color=txt[1])
        self.done[5] = state == "ok"

    # ------------------------------------------------------------ 6 form / discord
    def page_6(self):
        import formfill
        self.h1("ข้อมูลที่ใช้กรอกฟอร์ม", "จำไว้ใช้ทุกเดือน แก้ได้ทีหลังในหน้ากรอกฟอร์ม")
        g = ctk.CTkFrame(self.page, fg_color="transparent")
        g.pack(fill="x", padx=14)
        g.grid_columnconfigure(1, weight=1)
        self.discord = tk.StringVar(value=self.st.get("discord", ""))
        perm_labels = list(formfill.PERM_CHOICES.values())
        self.perm = tk.StringVar(value=formfill.PERM_CHOICES.get(self.st.get("perm", "yes"), perm_labels[0]))
        ctk.CTkLabel(g, text="Discord username", font=F(12), text_color=MUTED, width=150, anchor="w").grid(row=0, column=0, sticky="w", pady=4)
        ctk.CTkEntry(g, textvariable=self.discord, height=34, corner_radius=3, fg_color=CARD2, border_color=LINE,
                     font=F(12), placeholder_text="เช่น kiwikawa_01").grid(row=0, column=1, sticky="ew", pady=4)
        ctk.CTkLabel(g, text="Perm Items", font=F(12), text_color=MUTED, width=150, anchor="w").grid(row=1, column=0, sticky="w", pady=4)
        ctk.CTkOptionMenu(g, variable=self.perm, values=perm_labels, height=34, corner_radius=3, fg_color=CARD2,
                          button_color=CARD2, button_hover_color=LINE, dropdown_fg_color=CARD2,
                          font=F(12)).grid(row=1, column=1, sticky="ew", pady=4)
        self.para("Discord username ดูได้จาก: กดรูปตัวเองล่างซ้ายใน Discord แล้วกดไอคอนก๊อปข้างชื่อ (ไม่มี # และช่องว่าง)")
        self.para("")
        self.para("ลิงก์ฟอร์มจาก Discord (ไม่บังคับ)", TEXT, 13)
        self.para("ล็อกอินด้วยบัญชี Discord ที่อยู่ในเซิร์ฟเวอร์ครีเอเตอร์ไทย ครั้งเดียว แล้วโปรแกรมจะดึงลิงก์ฟอร์มจากประกาศให้เอง "
                  "(ไม่ล็อกอินก็ได้ ใช้วิธีวางข้อความประกาศแทน)")
        import discord_link
        import feedui
        feedui.DiscordLogin(self.page, self.app, discord_link.find_youtube_form,
                            "ลิงก์ YouTube Stream Form").pack(fill="x", padx=14, pady=(6, 0))

    def leave_6(self):
        import formfill
        self.st["discord"] = self.discord.get().strip()
        self.st["perm"] = next(k for k, v in formfill.PERM_CHOICES.items() if v == self.perm.get())
        self.app.remember()
        self.done[6] = bool(self.st["discord"])

    # ------------------------------------------------------------ 7 hotkey / autopilot
    def page_7(self):
        self.h1("ปุ่มลัดและ Autopilot")
        hk = self.app.hotkey
        self.para(f"ปุ่มลัดแคปภาพ: {snip.pretty(hk.combo)}", TEXT, 14)
        self.para("✓ ใช้ได้ กดตอนเปิด YouTube Studio แล้วลากให้ครอบแถบ URL + รูปปกไลฟ์ + กล่อง Concurrent viewers"
                  if not hk.error else f"✗ {hk.error}", GREEN if not hk.error else PINK)
        _btn(self.page, "เปลี่ยนปุ่มลัด…", lambda: dialogs.SettingsDialog(self.app), width=140).pack(anchor="w", padx=14, pady=6)
        self.para("")
        self.auto = tk.BooleanVar(value=self.st.get("autopilot", False))
        self.startup = tk.BooleanVar(value=self.app.startup_enabled())
        ctk.CTkSwitch(self.page, text="Autopilot: ทำงานเองเมื่อจบรอบ (วันที่ 11 เวลา PT)", variable=self.auto,
                      font=F(13), progress_color=TEAL_D).pack(anchor="w", padx=14, pady=4)
        self.para("ดึงไลฟ์ → แคปภาพ → คำนวณ → อัปขึ้น Drive → เด้งแจ้งให้คุณตรวจแล้วกรอกฟอร์ม (กด Submit เอง)")
        self.full = tk.BooleanVar(value=self.st.get("autopilot_submit", False))

        def full():
            if self.full.get():
                if self.app.ask_full_auto(self):
                    self.auto.set(True)
                else:
                    self.full.set(False)
        ctk.CTkSwitch(self.page, text="Full Auto: กรอกและกดส่งฟอร์มให้ด้วย ไม่ต้องกด Submit เอง", variable=self.full,
                      font=F(13), progress_color=PINK, command=full).pack(anchor="w", padx=14, pady=(10, 4))
        self.para("ส่งต่อเมื่อเช็คครบทุกอย่าง มีเวลา 60 วินาทีให้กดหยุดก่อนส่ง ถ้ามีอะไรไม่ตรงจะไม่ส่งและเด้งบอก")
        ctk.CTkSwitch(self.page, text="เช็คประกาศเองตอนเปิดเครื่อง และทุก 12 ชม. (ไม่มีงาน = ปิดตัวเอง)", variable=self.startup, font=F(13),
                      progress_color=TEAL_D).pack(anchor="w", padx=14, pady=(10, 4))
        self.para("แนะนำให้เปิดคู่กับ Autopilot โปรแกรมจะย่อรอไว้ที่ทาสก์บาร์")

    def leave_7(self):
        on = self.auto.get()
        if on and not self.st.get("autopilot"):
            self.app.mark_current_period_done()
        self.st["autopilot"] = on
        self.st["autopilot_submit"] = bool(on and self.full.get())
        self.app.set_startup(self.startup.get())
        self.app.remember()
        self.done[7] = True

    def _google_ok(self):
        if self.done.get(4):
            return True
        try:
            d, y = self.app.drive(), self.app.youtube()
            return bool(d and y and d.logged_in() and y.logged_in())
        except Exception:
            return False

    # ------------------------------------------------------------ 8 summary
    def page_8(self):
        self.h1("เสร็จแล้ว", "สรุปสถานะ ขั้นไหนยังไม่ครบ กลับไปทำได้ทุกเมื่อที่ ตั้งค่า → ตัวช่วยตั้งค่า")
        rows = [("แรงค์ / Region", f"{self.app.rank.get()} / {self.app.region.get()}", True),
                ("เรทค่าไลฟ์", "พร้อม" if core.has_rates() else "ยังไม่ได้ใส่", core.has_rates()),
                ("โฟลเดอร์รอบ", self.app.folder.get() or "ยังไม่ได้ตั้ง", bool(self.app.folder.get())),
                ("Google (Drive + YouTube)", "เชื่อมแล้ว" if self._google_ok() else "ยังไม่ครบ", self._google_ok()),
                ("เบราว์เซอร์ Studio", "พร้อม" if self.done.get(5) else "ยังไม่ได้ตรวจ", bool(self.done.get(5))),
                ("Discord username", self.st.get("discord") or "ยังไม่ได้ใส่", bool(self.st.get("discord"))),
                ("Autopilot", ("Full Auto (ส่งฟอร์มให้เลย)" if self.st.get("autopilot_submit") else "เปิด")
                 if self.st.get("autopilot") else "ปิด", True)]
        for name, val, ok in rows:
            r = ctk.CTkFrame(self.page, fg_color=CARD2, corner_radius=3)
            r.pack(fill="x", padx=14, pady=2)
            ctk.CTkLabel(r, text="✓" if ok else "•", font=F(14, "bold"), text_color=GREEN if ok else PINK,
                         width=30).pack(side="left", padx=(8, 0), pady=6)
            ctk.CTkLabel(r, text=name, font=F(12, "bold"), text_color=TEXT, width=200, anchor="w").pack(side="left")
            ctk.CTkLabel(r, text=val, font=F(12), text_color=MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        self.para("")
        self.para("ใช้งานประจำเดือน: แคปภาพด้วยปุ่มลัด (หรือกด ดึงไลฟ์อัตโนมัติ) → 04 คำนวณ → 05 อัปขึ้น Drive → 06 กรอกฟอร์ม → "
                  "ส่งเสร็จกด เริ่มเดือนใหม่", TEXT)
        self.done[8] = True
