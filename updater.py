"""Check GitHub Releases for a newer version and (for the .exe build) update in place."""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

APP_VERSION = "1.0.0"
REPO = "MrSmitety-DEV/oh-ccv-calculator"
ASSET_NAME = "OH-CCV-Calculator-Windows.zip"
EXE_NAME = "OH-CCV-Calculator.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def is_frozen():
    return getattr(sys, "frozen", False)


def check_latest(timeout=8):
    """Return dict(version, notes, url, page) if a newer release exists, else None."""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "oh-ccv-calculator"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    tag = data.get("tag_name", "")
    if _ver(tag) <= _ver(APP_VERSION):
        return None
    url = next((a["browser_download_url"] for a in data.get("assets", [])
                if a.get("name") == ASSET_NAME), None)
    return {"version": tag.lstrip("v"), "notes": data.get("body") or "",
            "url": url, "page": data.get("html_url") or RELEASES_PAGE}


def download_and_stage(url, progress=None):
    """Download the release zip and extract it. Returns the folder holding the new exe."""
    tmp = Path(tempfile.mkdtemp(prefix="ccv_update_"))
    zpath = tmp / ASSET_NAME
    req = urllib.request.Request(url, headers={"User-Agent": "oh-ccv-calculator"})
    with urllib.request.urlopen(req, timeout=30) as r, open(zpath, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)
    out = tmp / "new"
    with zipfile.ZipFile(zpath) as z:
        z.extractall(out)
    exe = next(out.rglob(EXE_NAME), None)
    if exe is None:
        raise RuntimeError("ไม่พบไฟล์โปรแกรมในไฟล์อัปเดต")
    return exe.parent


def apply_and_restart(new_dir):
    """Write a small batch file that waits for this process to exit, copies the new
    files over the install folder (keeping the user's own files), then relaunches."""
    install = Path(sys.executable).resolve().parent
    bat = Path(tempfile.gettempdir()) / "ccv_apply_update.bat"
    bat.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        ":wait\r\n"
        f'tasklist /FI "PID eq {os.getpid()}" | find "{os.getpid()}" >nul && '
        "(timeout /t 1 /nobreak >nul & goto wait)\r\n"
        f'robocopy "{new_dir}" "{install}" /E /NFL /NDL /NJH /NJS /NP >nul\r\n'
        f'start "" "{install / EXE_NAME}"\r\n'
        'del "%~f0"\r\n',
        encoding="utf-8")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000)  # CREATE_NO_WINDOW
