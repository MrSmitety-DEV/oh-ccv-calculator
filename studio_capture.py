"""Open YouTube Studio in a real Brave/Chrome/Edge window, scroll to the
"Concurrent viewers" card of each live and save a screenshot.

The browser uses its own profile (kept in AppData), so you sign in to YouTube
there once and it stays signed in. Uses the Chrome or Edge already installed
on the PC (no extra browser download).
"""
import time
from pathlib import Path

STUDIO = "https://studio.youtube.com"
VIEWPORT = {"width": 1600, "height": 1000}


class NeedLogin(Exception):
    pass


def find_brave():
    """brave.exe in the usual install places (per-user or all users)."""
    import os
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("PROGRAMFILES"),
                 os.environ.get("PROGRAMFILES(X86)")):
        if base:
            p = Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
            if p.exists():
                return p
    return None


BROWSERS = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge"}


class StudioBrowser:
    def __init__(self, profile_root, prefer="brave"):
        self.root = Path(profile_root)
        self.prefer = prefer if prefer in BROWSERS else "brave"

    def _launch(self, pw):
        order = [self.prefer] + [b for b in BROWSERS if b != self.prefer]
        last = None
        for name in order:
            kw = dict(headless=False, viewport=VIEWPORT, locale="en-US",
                      chromium_sandbox=True,  # keep the browser's sandbox on (no --no-sandbox)
                      args=["--disable-blink-features=AutomationControlled", "--lang=en-US"],
                      ignore_default_args=["--enable-automation"])
            if name == "brave":
                exe = find_brave()
                if not exe:
                    last = "ไม่พบ Brave ในเครื่อง"
                    continue
                kw["executable_path"] = str(exe)
            else:
                kw["channel"] = name
            try:
                # its own profile folder per browser (separate from your everyday profile)
                return pw.chromium.launch_persistent_context(str(self.root / name), **kw)
            except Exception as e:  # not installed / failed → try the next one
                last = e
        raise RuntimeError(f"เปิด Brave / Chrome / Edge ไม่ได้: {last}")

    # ------------------------------------------------------------ login
    def login(self, on_status=None):
        """Open Studio and wait until the user closes the browser window."""
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            ctx = self._launch(pw)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(STUDIO)
            if on_status:
                on_status("ล็อกอิน YouTube ในหน้าต่างเบราว์เซอร์ที่เปิดขึ้นมา เสร็จแล้วปิดหน้าต่างนั้นได้เลย")
            try:
                page.wait_for_event("close", timeout=0)
            except Exception:
                pass
            try:
                ctx.close()
            except Exception:
                pass

    # ------------------------------------------------------------ capture
    @staticmethod
    def _logged_out(page):
        return "accounts.google.com" in page.url or "ServiceLogin" in page.url

    def capture(self, video_ids, out_dir, on_progress=None, names=None):
        """Screenshot the insights page of every video. Returns {video_id: Path or error str}."""
        from playwright.sync_api import sync_playwright
        out_dir = Path(out_dir)
        result = {}
        with sync_playwright() as pw:
            ctx = self._launch(pw)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                for i, vid in enumerate(video_ids, 1):
                    if on_progress:
                        on_progress(i, len(video_ids), vid)
                    try:
                        name = (names or {}).get(vid) or f"live_{vid}.png"
                        result[vid] = self._one(page, vid, out_dir / name)
                    except NeedLogin:
                        raise
                    except Exception as e:
                        result[vid] = f"แคปไม่สำเร็จ: {str(e).splitlines()[0][:120]}"
            finally:
                try:
                    ctx.close()
                except Exception:
                    pass
        return result

    def _one(self, page, vid, path):
        page.goto(f"{STUDIO}/video/{vid}/analytics/hub_overview", wait_until="domcontentloaded")
        if self._logged_out(page):
            raise NeedLogin()
        card = page.get_by_text("Concurrent viewers", exact=True).first
        found = False
        for _ in range(25):  # the card is further down and loads lazily: scroll until it shows
            try:
                card.wait_for(state="visible", timeout=1200)
                found = True
                break
            except Exception:
                if self._logged_out(page):
                    raise NeedLogin()
                page.mouse.move(VIEWPORT["width"] * 0.55, VIEWPORT["height"] * 0.6)
                page.mouse.wheel(0, 500)
        if not found:
            raise RuntimeError("ไม่พบกล่อง Concurrent viewers (Studio ต้องเป็นภาษาอังกฤษ และเป็นวิดีโอไลฟ์)")
        card.evaluate("e => e.scrollIntoView({block: 'center'})")
        # wait for the Peak / Average numbers and the chart to finish drawing
        try:
            page.get_by_text("Average", exact=True).first.wait_for(state="visible", timeout=8000)
        except Exception:
            pass
        time.sleep(1.5)
        path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(path))
        return path
