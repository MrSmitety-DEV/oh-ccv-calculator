"""Open YouTube Studio in a real Brave / Chrome / Edge window, scroll to the
"Concurrent viewers" card of each live and save a screenshot.

Talks to the browser directly through its built-in DevTools protocol (no extra
browser-automation runtime to ship). The browser uses its own profile folder in
AppData, so you sign in to YouTube there once and it stays signed in.
"""
import base64
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import gform

STUDIO = "https://studio.youtube.com"
VIEWPORT = {"width": 1600, "height": 1000}
BROWSERS = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge"}


class NeedLogin(Exception):
    pass


def _candidates(name):
    env = os.environ.get
    bases = [env("LOCALAPPDATA"), env("PROGRAMFILES"), env("PROGRAMFILES(X86)")]
    rel = {"brave": Path("BraveSoftware/Brave-Browser/Application/brave.exe"),
           "chrome": Path("Google/Chrome/Application/chrome.exe"),
           "msedge": Path("Microsoft/Edge/Application/msedge.exe")}[name]
    out = [Path(b) / rel for b in bases if b]
    for exe in {"brave": ["brave-browser", "brave"], "chrome": ["google-chrome", "chromium"],
                "msedge": ["microsoft-edge"]}[name]:  # Linux / macOS (testing)
        w = shutil.which(exe)
        if w:
            out.append(Path(w))
    return out


def find_browser(name):
    for p in _candidates(name):
        if p.exists():
            return p
    return None


def find_brave():
    return find_browser("brave")


# ---------------------------------------------------------------- DevTools session
class _Page:
    """Minimal DevTools-protocol client for one tab."""

    def __init__(self, ws_url):
        import websocket
        self.ws = websocket.create_connection(ws_url, timeout=60, suppress_origin=True)
        self._id = 0

    def call(self, method, **params):
        self._id += 1
        my = self._id
        self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message", str(msg["error"])))
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


class _Browser:
    def __init__(self, exe, profile):
        profile.mkdir(parents=True, exist_ok=True)
        port_file = profile / "DevToolsActivePort"
        if port_file.exists():
            port_file.unlink()
        args = [str(exe), f"--user-data-dir={profile}", "--remote-debugging-port=0",
                "--no-first-run", "--no-default-browser-check", "--lang=en-US", *gform.FLAGS,
                f"--window-size={VIEWPORT['width']},{VIEWPORT['height'] + 140}", "about:blank"]
        args[1:1] = os.environ.get("CCV_BROWSER_EXTRA_ARGS", "").split()  # testing hook
        flags = 0x08000000 if os.name == "nt" else 0  # no console window
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     cwd=str(profile), creationflags=flags)
        for _ in range(150):  # the browser writes its DevTools port here when ready
            if port_file.exists():
                txt = port_file.read_text().split()
                if txt:
                    self.port = int(txt[0])
                    break
            if self.proc.poll() is not None:
                raise RuntimeError("เบราว์เซอร์ปิดตัวทันที (ถ้าหน้าต่างของโปรแกรมเปิดค้างอยู่ ให้ปิดก่อน)")
            time.sleep(0.2)
        else:
            raise RuntimeError("เปิดเบราว์เซอร์ไม่สำเร็จ")

    def page(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=10) as r:
            tabs = [t for t in json.loads(r.read()) if t.get("type") == "page"]
        if not tabs:
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT")
            with urllib.request.urlopen(req, timeout=10) as r:
                tabs = [json.loads(r.read())]
        p = _Page(tabs[0]["webSocketDebuggerUrl"])
        p.call("Page.enable")
        p.call("Emulation.setDeviceMetricsOverride", width=VIEWPORT["width"], height=VIEWPORT["height"],
               deviceScaleFactor=1, mobile=False)
        return p

    def close(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=3) as r:
                ws = json.loads(r.read())["webSocketDebuggerUrl"]
            b = _Page(ws)
            try:
                b.call("Browser.close")
            except Exception:
                pass
            b.close()
        except Exception:
            pass
        try:
            self.proc.wait(10)
        except Exception:
            self.proc.kill()


# ---------------------------------------------------------------- public API
class StudioBrowser:
    def __init__(self, profile_root, prefer="brave", wait=0):
        self.root = Path(profile_root)
        self.prefer = prefer if prefer in BROWSERS else "brave"
        self.wait = wait

    def _pick(self):
        for name in [self.prefer] + [b for b in BROWSERS if b != self.prefer]:
            exe = find_browser(name)
            if exe:
                return name, exe
        raise RuntimeError("ไม่พบ Brave / Chrome / Edge ในเครื่อง")

    def _open(self):
        name, exe = self._pick()
        with gform.my_turn(self.root / name, self.wait):
            return _Browser(exe, self.root / name)  # own profile, separate from everyday browsing

    def login(self, on_status=None):
        """Open Studio and wait until the user closes the browser window."""
        b = self._open()
        try:
            p = b.page()
            p.call("Emulation.clearDeviceMetricsOverride")
            p.call("Page.navigate", url=STUDIO)
            p.close()
            if on_status:
                on_status("ล็อกอิน YouTube ในหน้าต่างเบราว์เซอร์ที่เปิดขึ้นมา เสร็จแล้วปิดหน้าต่างนั้นได้เลย")
            b.proc.wait()
        finally:
            if b.proc.poll() is None:
                b.close()

    def check_studio(self):
        """Open Studio once: 'ok', 'logged_out' or 'not_english' (+ the page language)."""
        b = self._open()
        try:
            p = b.page()
            p.call("Page.navigate", url=STUDIO)
            time.sleep(5)
            if self._logged_out(p):
                return "logged_out", ""
            lang = p.js("document.documentElement.lang || ''") or ""
            p.close()
            return ("ok" if lang.lower().startswith("en") else "not_english"), lang
        finally:
            b.close()

    def capture(self, video_ids, out_dir, on_progress=None, names=None):
        """Screenshot the insights page of every video. Returns {video_id: Path or error str}."""
        out_dir = Path(out_dir)
        result = {}
        b = self._open()
        try:
            p = b.page()
            for i, vid in enumerate(video_ids, 1):
                if on_progress:
                    on_progress(i, len(video_ids), vid)
                try:
                    name = (names or {}).get(vid) or f"live_{vid}.png"
                    result[vid] = self._one(p, vid, out_dir / name)
                except NeedLogin:
                    raise
                except Exception as e:
                    result[vid] = f"แคปไม่สำเร็จ: {str(e).splitlines()[0][:120]}"
            p.close()
        finally:
            b.close()
        return result

    def open_form(self, url, make_params, on_status=None, auto=None, wait_login=300):
        """Fill the Google Form (and send it, see gform.run) with the account signed in here.
        The window stays open when there is something for you to look at."""
        b = self._open()
        keep = False
        try:
            p = b.page()
            p.call("Emulation.clearDeviceMetricsOverride")
            res = gform.run(p, url, make_params, on_status, wait_login, auto)
            keep = res["state"] in ("filled", "held", "unknown")
            p.close()
            return res
        finally:
            if not keep:
                b.close()

    # ------------------------------------------------------------ one video
    _FIND = """(() => {
      const x = document.evaluate("//*[normalize-space(text())='Concurrent viewers']", document, null,
                                  XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (!x) return null;
      const r = x.getBoundingClientRect();
      return {visible: r.width > 0 && r.top >= 0 && r.bottom <= innerHeight};
    })()"""
    _CENTER = """(() => {
      const x = document.evaluate("//*[normalize-space(text())='Concurrent viewers']", document, null,
                                  XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (x) x.scrollIntoView({block: 'center'});
      return !!x;
    })()"""

    @staticmethod
    def _logged_out(p):
        href = p.js("location.href") or ""
        return "accounts.google.com" in href or "ServiceLogin" in href

    def _one(self, p, vid, path, base=STUDIO):
        p.call("Page.navigate", url=f"{base}/video/{vid}/analytics/hub_overview")
        time.sleep(3)
        if self._logged_out(p):
            raise NeedLogin()
        found = False
        for _ in range(30):  # the card is further down and loads lazily: scroll until it shows
            st = p.js(self._FIND)
            if st and st.get("visible"):
                found = True
                break
            if self._logged_out(p):
                raise NeedLogin()
            if st is None:
                p.call("Input.dispatchMouseEvent", type="mouseWheel", x=VIEWPORT["width"] * 0.55,
                       y=VIEWPORT["height"] * 0.6, deltaX=0, deltaY=500)
            else:
                p.js(self._CENTER)
            time.sleep(0.8)
        if not found:
            raise RuntimeError("ไม่พบกล่อง Concurrent viewers (Studio ต้องเป็นภาษาอังกฤษ และเป็นวิดีโอไลฟ์)")
        p.js(self._CENTER)
        time.sleep(2)  # let the Peak / Average numbers and the chart finish drawing
        shot = p.call("Page.captureScreenshot", format="png")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(shot["data"]))
        return path
