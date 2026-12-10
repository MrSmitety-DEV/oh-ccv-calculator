"""Upload a round folder to Google Drive and share it as "anyone with the link can view".

Needs an OAuth client file (client_secret*.json, type "Desktop app") from
Google Cloud Console. Uses the drive.file scope: the program can only see and
change files it created itself, nothing else in your Drive.
"""
import json
import mimetypes
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME = "application/vnd.google-apps.folder"


class Drive:
    def __init__(self, client_file, token_file):
        self.client_file = Path(client_file) if client_file else None
        self.token_file = Path(token_file)
        self._svc = None

    # ------------------------------------------------------------ auth
    def _creds(self, interactive=True):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        creds = None
        if self.token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_file), SCOPES)
            except Exception:
                creds = None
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
        flow = InstalledAppFlow.from_client_secrets_file(str(self.client_file), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="ล็อกอินสำเร็จ ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย")
        self._save(creds)
        return creds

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
            f = self.service().files().get(fileId=fid, fields="id, trashed").execute()
            return not f.get("trashed")
        except Exception:
            return False

    def _make_folder(self, name, parent=None):
        meta = {"name": name, "mimeType": FOLDER_MIME}
        if parent:
            meta["parents"] = [parent]
        return self.service().files().create(body=meta, fields="id").execute()["id"]

    def _existing(self, folder_id):
        q = f"'{folder_id}' in parents and trashed = false"
        out, token = {}, None
        while True:
            res = self.service().files().list(q=q, fields="nextPageToken, files(id, name, size)",
                                              pageToken=token, pageSize=200).execute()
            for f in res.get("files", []):
                out[f["name"]] = f
            token = res.get("nextPageToken")
            if not token:
                return out

    def upload_folder(self, local, folder_id=None, parent_id=None, share=True,
                      extra_files=(), progress=None):
        """Upload every image (+ extra files) in `local` into a Drive folder named like
        the local folder. Re-uses folder_id if it still exists, uploads only new or
        changed files. Returns (folder_id, link)."""
        from googleapiclient.http import MediaFileUpload
        local = Path(local)
        svc = self.service()
        if not folder_id or not self._folder_alive(folder_id):
            folder_id = self._make_folder(local.name, parent_id)
        have = self._existing(folder_id)
        files = sorted(p for p in local.iterdir() if p.is_file() and
                       (p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
                        or p.name in extra_files))
        for i, p in enumerate(files, 1):
            if progress:
                progress(i, len(files), p.name)
            mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            media = MediaFileUpload(str(p), mimetype=mime, resumable=False)
            old = have.get(p.name)
            if old is None:
                svc.files().create(body={"name": p.name, "parents": [folder_id]},
                                   media_body=media, fields="id").execute()
            elif int(old.get("size") or -1) != p.stat().st_size:
                svc.files().update(fileId=old["id"], media_body=media).execute()
        if share:
            svc.permissions().create(fileId=folder_id,
                                     body={"type": "anyone", "role": "reader"},
                                     fields="id").execute()
        link = svc.files().get(fileId=folder_id, fields="webViewLink").execute()["webViewLink"]
        return folder_id, link


def check_client_file(path):
    """Quick sanity check that the chosen file is a Desktop OAuth client."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return False
    return "installed" in data
