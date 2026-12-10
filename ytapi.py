"""Read your own live streams and their concurrent-viewer numbers from the YouTube APIs.

Uses the same OAuth client file as Google Drive. Needs "YouTube Data API v3" and
"YouTube Analytics API" enabled in that Google Cloud project. Read-only scopes.
"""
import datetime as dt
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
PT = "America/Los_Angeles"  # the creator program counts days in Pacific Time


def _pt():
    from zoneinfo import ZoneInfo
    return ZoneInfo(PT)


def period_bounds_utc(start_date, end_date):
    """[start 00:00 PT, end+1 00:00 PT) as aware UTC datetimes."""
    tz = _pt()
    a = dt.datetime.combine(start_date, dt.time(0, 0), tz)
    b = dt.datetime.combine(end_date + dt.timedelta(days=1), dt.time(0, 0), tz)
    return a.astimezone(dt.timezone.utc), b.astimezone(dt.timezone.utc)


def _parse_ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


class YouTube:
    def __init__(self, client_file, token_file):
        self.client_file = Path(client_file) if client_file else None
        self.token_file = Path(token_file)
        self._yt = self._ya = None

    def _creds(self, interactive=True):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        creds = None
        if self.token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_file))
            except Exception:
                creds = None
        if creds and not set(SCOPES) <= set(creds.scopes or []):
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
            raise RuntimeError("ยังไม่ได้เลือกไฟล์ OAuth client (client_secret.json) ในหน้าตั้งค่า")
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(str(self.client_file), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="ล็อกอิน YouTube สำเร็จ ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย")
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

    def logout(self):
        self._yt = self._ya = None
        if self.token_file.exists():
            self.token_file.unlink()

    def _services(self):
        if self._yt is None:
            from googleapiclient.discovery import build
            c = self._creds()
            self._yt = build("youtube", "v3", credentials=c, cache_discovery=False)
            self._ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
        return self._yt, self._ya

    # ------------------------------------------------------------ data
    def completed_lives(self, start_date, end_date):
        """Lives that STARTED inside the period (PT). Returns list of dicts:
        video_id, title, start, end, duration_h."""
        yt, _ = self._services()
        a, b = period_bounds_utc(start_date, end_date)
        out, token = [], None
        while True:
            res = yt.liveBroadcasts().list(part="snippet", broadcastStatus="completed",
                                           broadcastType="all", maxResults=50,
                                           pageToken=token).execute()
            older = False
            for it in res.get("items", []):
                sn = it.get("snippet", {})
                s, e = _parse_ts(sn.get("actualStartTime")), _parse_ts(sn.get("actualEndTime"))
                if not s or not e:
                    continue
                if s < a:
                    older = True
                    continue
                if s >= b:
                    continue
                out.append({"video_id": it["id"], "title": sn.get("title", ""),
                            "text": sn.get("title", "") + " " + sn.get("description", ""),
                            "start": s, "end": e, "duration_h": (e - s).total_seconds() / 3600})
            token = res.get("nextPageToken")
            # results come newest first; stop once we are past the period
            if not token or older:
                break
        out.sort(key=lambda x: x["start"])
        try:  # tags live on the video, not the broadcast
            ids = [l["video_id"] for l in out]
            for i in range(0, len(ids), 50):
                res = yt.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()
                tags = {v["id"]: v.get("snippet", {}).get("tags") or [] for v in res.get("items", [])}
                for l in out[i:i + 50]:
                    l["text"] += " " + " ".join(tags.get(l["video_id"], []))
        except Exception:
            pass
        return out

    def concurrent(self, video_ids, start_date):
        """{video_id: (avg, peak)} from YouTube Analytics."""
        if not video_ids:
            return {}
        _, ya = self._services()
        out = {}
        for i in range(0, len(video_ids), 200):
            chunk = video_ids[i:i + 200]
            res = ya.reports().query(
                ids="channel==MINE", startDate=start_date.isoformat(),
                endDate=dt.date.today().isoformat(),
                metrics="averageConcurrentViewers,peakConcurrentViewers",
                dimensions="video", filters="video==" + ",".join(chunk)).execute()
            cols = [h["name"] for h in res.get("columnHeaders", [])]
            for row in res.get("rows", []) or []:
                d = dict(zip(cols, row))
                out[d["video"]] = (d.get("averageConcurrentViewers"), d.get("peakConcurrentViewers"))
        return out


def api_problem(err):
    """Turn a Google API error into (thai message, link to fix) when an API is switched off."""
    msg = str(err)
    links = {"youtubeanalytics": ("ยังไม่ได้เปิด YouTube Analytics API",
                                  "https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com"),
             "youtube.googleapis": ("ยังไม่ได้เปิด YouTube Data API v3",
                                    "https://console.cloud.google.com/apis/library/youtube.googleapis.com"),
             "drive.googleapis": ("ยังไม่ได้เปิด Google Drive API",
                                  "https://console.cloud.google.com/apis/library/drive.googleapis.com")}
    low = msg.lower()
    if "has not been used" in low or "disabled" in low or "accessnotconfigured" in low:
        for key, val in links.items():
            if key in low:
                return val
    return (msg.splitlines()[0][:160], None)


def check_youtube(yt):
    """(channel title, None) or (None, (message, link))."""
    try:
        y, a = yt._services()
        res = y.channels().list(part="snippet", mine=True).execute()
        items = res.get("items") or []
        if not items:
            return None, ("บัญชีนี้ไม่มีช่อง YouTube (ถ้าช่องเป็น Brand Account ให้ล็อกอินใหม่แล้วเลือกช่อง)", None)
        title = items[0]["snippet"]["title"]
        today = dt.date.today()
        a.reports().query(ids="channel==MINE", startDate=(today - dt.timedelta(days=7)).isoformat(),
                          endDate=today.isoformat(), metrics="views").execute()
        return title, None
    except Exception as e:
        return None, api_problem(e)
