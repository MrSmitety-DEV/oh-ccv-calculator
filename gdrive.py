"""Upload a round folder to Google Drive and share it as "anyone with the link can view".

Needs an OAuth client file (client_secret*.json, type "Desktop app") from
Google Cloud Console. Uses the drive.file scope: the program can only see and
change files it created itself, nothing else in your Drive.
"""
import json
import mimetypes
from pathlib import Path

SCOPE_FILE = "https://www.googleapis.com/auth/drive.file"
SCOPE_FULL = "https://www.googleapis.com/auth/drive"  # needed to put files inside a folder you made yourself
SCOPES = [SCOPE_FILE]
FOLDER_MIME = "application/vnd.google-apps.folder"


class Drive:
    def __init__(self, client_file, token_file, full_access=False):
        self.client_file = Path(client_file) if client_file else None
        self.token_file = Path(token_file)
        self.scopes = [SCOPE_FULL] if full_access else [SCOPE_FILE]
        self._svc = None

    # ------------------------------------------------------------ auth
    def _creds(self, interactive=True):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        creds = None
        if self.token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_file))
            except Exception:
                creds = None
        if creds and not self._enough(creds):
            creds = None  # token was made for a smaller permission: log in again
        if creds and creds.valid:
            return creds
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self._save(creds)
                return creds
            except Exception:
                creds = None
        if not interactive:
            return None
        if not self.client_file or not self.client_file.exists():
            raise RuntimeError("ยังไม่ได้เลือกไฟล์ OAuth client (client_secret.json)")
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(str(self.client_file), self.scopes)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="ล็อกอินสำเร็จ ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย")
        self._save(creds)
        return creds

    def _enough(self, creds):
        have = set(creds.scopes or [])
        return SCOPE_FULL in have or all(sc in have for sc in self.scopes)

    def _save(self, creds):
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(creds.to_json(), encoding="utf-8")

    def logged_in(self):
        try:
            return self._creds(interactive=False) is not None
        except Exception:
            return False

    def login(self):
        self._svc = None
        return self.service()

    def logout(self):
        self._svc = None
        if self.token_file.exists():
            self.token_file.unlink()

    def service(self):
        if self._svc is None:
            from googleapiclient.discovery import build
            self._svc = build("drive", "v3", credentials=self._creds(), cache_discovery=False)
        return self._svc

    def account_email(self):
        try:
            about = self.service().about().get(fields="user(emailAddress)").execute()
            return about["user"]["emailAddress"]
        except Exception:
            return ""

    # ------------------------------------------------------------ upload
    def _folder_alive(self, fid):
        try:
            f = self.service().files().get(fileId=fid, fields="id, trashed", supportsAllDrives=True).execute()
            return not f.get("trashed")
        except Exception:
            return False

    def _make_folder(self, name, parent=None):
        meta = {"name": name, "mimeType": FOLDER_MIME}
        if parent:
            meta["parents"] = [parent]
        return self.service().files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]

    def _existing(self, folder_id):
        q = f"'{folder_id}' in parents and trashed = false"
        out, token = {}, None
        while True:
            res = self.service().files().list(q=q, fields="nextPageToken, files(id, name, size)",
                                              pageToken=token, pageSize=200, supportsAllDrives=True,
                                              includeItemsFromAllDrives=True).execute()
            for f in res.get("files", []):
                out[f["name"]] = f
            token = res.get("nextPageToken")
            if not token:
                return out

    def folder_name(self, fid):
        f = self.service().files().get(fileId=fid, fields="name, mimeType, trashed",
                                       supportsAllDrives=True).execute()
        if f.get("mimeType") != FOLDER_MIME or f.get("trashed"):
            raise RuntimeError("ลิงก์นี้ไม่ใช่โฟลเดอร์ หรือโฟลเดอร์อยู่ในถังขยะ")
        return f["name"]

    def upload_folder(self, local, files, folder_id=None, parent_id=None, share=True,
                      prune=True, progress=None):
        """Upload exactly `files` (paths inside `local`) into a Drive folder named like the
        local folder, created inside `parent_id` (or My Drive). Re-uses folder_id if it still
        exists (moving it into parent_id if needed). Files already there that are not in
        `files` are moved to the Drive trash when prune=True. Returns (folder_id, link)."""
        from googleapiclient.http import MediaFileUpload
        local = Path(local)
        svc = self.service()
        if folder_id and self._folder_alive(folder_id):
            if parent_id:
                cur = svc.files().get(fileId=folder_id, fields="parents",
                                      supportsAllDrives=True).execute().get("parents", [])
                if parent_id not in cur:
                    svc.files().update(fileId=folder_id, addParents=parent_id,
                                       removeParents=",".join(cur), fields="id",
                                       supportsAllDrives=True).execute()
        else:
            folder_id = self._make_folder(local.name, parent_id)
        have = self._existing(folder_id)
        files = [Path(f) for f in files]
        names = {f.name for f in files}
        for i, p in enumerate(files, 1):
            if progress:
                progress(i, len(files), p.name)
            mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            media = MediaFileUpload(str(p), mimetype=mime, resumable=False)
            old = have.get(p.name)
            if old is None:
                svc.files().create(body={"name": p.name, "parents": [folder_id]},
                                   media_body=media, fields="id", supportsAllDrives=True).execute()
            elif int(old.get("size") or -1) != p.stat().st_size:
                svc.files().update(fileId=old["id"], media_body=media,
                                   supportsAllDrives=True).execute()
        removed = 0
        if prune:
            for name, f in have.items():
                if name not in names:
                    svc.files().update(fileId=f["id"], body={"trashed": True},
                                       supportsAllDrives=True).execute()
                    removed += 1
        if share:
            svc.permissions().create(fileId=folder_id, body={"type": "anyone", "role": "reader"},
                                     fields="id", supportsAllDrives=True).execute()
        link = svc.files().get(fileId=folder_id, fields="webViewLink",
                               supportsAllDrives=True).execute()["webViewLink"]
        return folder_id, link, removed


def parse_folder_id(text):
    """Folder id from a Drive link (…/folders/<id>) or a bare id."""
    import re
    text = (text or "").strip()
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,})", text) or re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", text)
    if m:
        return m.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9_-]{10,}", text) else None


def check_client_file(path):
    """Quick sanity check that the chosen file is a Desktop OAuth client."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return False
    return "installed" in data
