"""Core logic for MrSmitety CCV Calculator: OCR parsing + best-combination search.

Rules come from the Once Human Creator Program (Gold, Monthly Regular Task,
"Twitch & YouTube Livestream Rewards").
"""
import itertools
import re
from pathlib import Path

# ---------------------------------------------------------------- rules
# Rates / rank standards are NOT shipped in the code. They are read from
# ccv_rules.json (copy ccv_rules.example.json and fill it from your own
# Creator Program document).
import json as _json
import os as _os
import sys as _sys

RULES_NAME = "ccv_rules.json"
EMPTY_RULES = {
    "ranks": ["Bronze", "Silver", "Gold"],
    "live_reward_ranks": ["Gold"],
    "defaults": {"min_lives": 1, "min_hours": 0, "max_hours": 999},
    "regions": {"SEA": {"live_tiers": [[0, 0, 0]]}},
    "rank_tasks": {},
    "rank_standards": {},
}
CFG = dict(EMPTY_RULES)
CFG_PATH = None


def rules_search_paths():
    here = Path(getattr(_sys, "_MEIPASS", Path(__file__).resolve().parent))
    exe_dir = Path(_sys.executable).resolve().parent if getattr(_sys, "frozen", False) else here
    appdata = Path(_os.environ.get("APPDATA", Path.home())) / "MrSmitetyCCV"
    return [appdata / RULES_NAME, exe_dir / RULES_NAME, here / RULES_NAME]


def user_rules_path():
    return rules_search_paths()[0]


def load_rules(path=None):
    """Load rules from path (or the first ccv_rules.json found). Returns path or None."""
    global CFG, CFG_PATH
    paths = [Path(path)] if path else rules_search_paths()
    for p in paths:
        try:
            data = _json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        cfg = dict(EMPTY_RULES)
        cfg.update({k: v for k, v in data.items() if not k.startswith("_")})
        if not cfg.get("regions"):
            continue
        CFG, CFG_PATH = cfg, p
        return p
    CFG, CFG_PATH = dict(EMPTY_RULES), None
    return None


def has_rates():
    return any(r[1] for reg in CFG["regions"].values() for r in reg.get("live_tiers", []))


def regions():
    return list(CFG["regions"])


def ranks():
    return list(CFG["ranks"])


def default_rules():
    d = {"min_lives": 1, "min_hours": 0, "max_hours": 999}
    d.update(CFG.get("defaults") or {})
    return d


DEFAULT_RULES = {"min_lives": 1, "min_hours": 0.0, "max_hours": 999.0}


def _tiers(region):
    reg = CFG["regions"].get(region) or next(iter(CFG["regions"].values()))
    tiers = sorted(reg.get("live_tiers") or [[0, 0, 0]], key=lambda r: r[0])
    return [tuple(t) for t in tiers]


def tier_for(acv, region="SEA"):
    rows = _tiers(region)
    row = rows[0]
    for r in rows:
        if acv >= r[0]:
            row = r
    return row


def tier_label(acv, region="SEA"):
    rows = _tiers(region)
    row = tier_for(acv, region)
    i = rows.index(row)
    lo = row[0]
    hi = rows[i + 1][0] - 1 if i + 1 < len(rows) else None
    if i == 0 and len(rows) > 1:
        return f"<{rows[1][0]}"
    return f"{lo}-{hi}" if hi is not None else f"≥{lo}"


def rank_tasks(rank):
    return CFG.get("rank_tasks", {}).get(rank, [])


def rank_standards(rank, region):
    st = CFG.get("rank_standards", {}).get(rank, {})
    if isinstance(st, list):
        return list(st)
    return list(st.get(region, [])) + list(st.get("all", []))


def live_reward_ranks():
    return set(CFG.get("live_reward_ranks", []))


# ---------------------------------------------------------------- time
def parse_duration(text):
    """'11:53:40' or '53:40' -> hours (float). None if not a duration."""
    m = re.fullmatch(r"\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s*", text or "")
    if not m:
        return None
    h = int(m.group(1) or 0)
    return h + int(m.group(2)) / 60 + int(m.group(3)) / 3600


def fmt_hours(h):
    s = int(round(h * 3600))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ---------------------------------------------------------------- OCR
_engine = None


def get_engine():
    """OCR engine. Prefers the new `rapidocr` package (works on Python 3.13/3.14);
    falls back to the older `rapidocr_onnxruntime` (Python <= 3.12)."""
    global _engine
    if _engine is None:
        try:
            import logging
            from rapidocr import RapidOCR
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
            _engine = ("v3", RapidOCR())
        except ImportError:
            from rapidocr_onnxruntime import RapidOCR
            _engine = ("v1", RapidOCR())
    return _engine


def ocr(img):
    """Run OCR on bytes / ndarray. Returns [(box, text, score), ...]."""
    kind, eng = get_engine()
    if kind == "v3":
        r = eng(img)
        if r is None or r.txts is None:
            return []
        return [(b.tolist() if hasattr(b, "tolist") else b, t, sc)
                for b, t, sc in zip(r.boxes, r.txts, r.scores)]
    res, _ = eng(img)
    return res or []


DUR_RE = re.compile(r"\d{1,2}:\d{2}:\d{2}|\d{1,2}:\d{2}")


def _load(path):
    """cv2.imread can't open Thai/Unicode paths on Windows; decode bytes instead."""
    import cv2
    import numpy as np
    try:
        return cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def _read_badge(path, your_y, side=None):
    """OCR the duration badge (bottom-right of the thumbnail)."""
    import cv2
    im = _load(path)
    if im is None:
        return None
    h, w = im.shape[:2]
    y0, y1 = max(0, int(your_y) - 60), max(1, int(your_y) - 8)
    x1 = int(side) if side else int(w * 0.125)
    crop = im[y0:y1, max(0, int(x1 * 0.4)):max(1, x1)]
    if crop.size == 0:
        return None
    crop = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, binv = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)
    for img in (cv2.cvtColor(binv, cv2.COLOR_GRAY2BGR), crop):
        for _b, txt, _c in ocr(img):
            m = DUR_RE.search(txt.replace(" ", ""))
            if m and parse_duration(m.group(0)):
                return parse_duration(m.group(0))
    return None


def _num(t):
    t = t.replace(",", "").strip()
    return int(t) if re.fullmatch(r"\d{1,6}", t) else None


def parse_screenshot(path):
    """Read one YouTube Studio 'Video insights' screenshot.

    Returns dict: video_id, title, duration_h, peak, avg, note.
    Missing values are None (user can type them in the table).
    """
    try:
        data = Path(path).read_bytes()  # bytes: works with Thai paths on Windows
        res = ocr(data)
    except Exception:
        res = None
    items = []
    for box, txt, _conf in res or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        txt = txt.strip()
        x0, x1 = min(xs), max(xs)
        if re.fullmatch(r"\d+(\s+\d+)+", txt):
            # OCR glued "80   43" into one box: split, spreading x by character position
            for m in re.finditer(r"\d+", txt):
                x = x0 + (x1 - x0) * m.start() / max(1, len(txt))
                items.append({"t": m.group(0), "x": x, "y": min(ys),
                              "cx": x, "cy": sum(ys) / 4})
            continue
        items.append({"t": txt, "x": x0, "y": min(ys),
                      "cx": sum(xs) / 4, "cy": sum(ys) / 4})
    out = {"video_id": None, "title": "", "duration_h": None,
           "peak": None, "avg": None, "note": ""}
    if not items:
        out["note"] = "อ่านภาพไม่ได้"
        return out
    width = max(i["x"] for i in items) + 200

    for i in items:
        m = re.search(r"/video/([A-Za-z0-9_-]{8,12})", i["t"].replace(" ", ""))
        if m:
            out["video_id"] = m.group(1)
            break

    # left sidebar (thumbnail + title) ends where the main column starts
    main = [i for i in items if i["t"].lower().startswith(("concurrent", "reach", "engagement",
                                                           "video insights", "how viewers"))]
    side = (min(i["x"] for i in main) - 15) if main else width * 0.12
    your = [i for i in items if i["t"].lower().startswith("your video") and i["x"] < side]
    your_y = your[0]["y"] if your else None

    # title line under "Your video"
    if your_y is not None:
        below = [i for i in items if i["x"] < side and 0 < i["y"] - your_y < 50]
        if below:
            out["title"] = sorted(below, key=lambda i: i["y"])[0]["t"]

    # duration badge on the thumbnail: OCR a cleaned crop of that corner,
    # then fall back to anything duration-like in the sidebar above "Your video"
    dur = None
    if your_y is not None:
        dur = _read_badge(path, your_y, side)
    if dur is None:
        for i in sorted(items, key=lambda i: i["y"]):
            if i["x"] < side and (your_y is None or i["y"] < your_y):
                m = DUR_RE.search(i["t"])
                if m:
                    dur = parse_duration(m.group(0))
                    break
    out["duration_h"] = dur or None

    # Concurrent viewers card: numbers sit right above "Peak" / "Average"
    cv = [i for i in items if "concurrent" in i["t"].lower()]
    if not cv:
        out["note"] = "ไม่พบ Concurrent viewers ในภาพ"
        return out
    cv = cv[0]

    def value_above(label):
        labels = [i for i in items if i["t"].lower().startswith(label)
                  and 0 < i["cy"] - cv["cy"] < 200 and abs(i["x"] - cv["x"]) < 300]
        if not labels:
            return None
        lab = sorted(labels, key=lambda i: i["cy"])[0]
        nums = [i for i in items if _num(i["t"]) is not None
                and 0 < lab["cy"] - i["cy"] < 70 and abs(i["x"] - lab["x"]) < 40]
        if not nums:
            return None
        return _num(sorted(nums, key=lambda i: lab["cy"] - i["cy"])[0]["t"])

    out["peak"] = value_above("peak")
    out["avg"] = value_above("average")
    missing = [n for n, k in (("ความยาว", "duration_h"), ("Peak", "peak"),
                              ("Average", "avg")) if out[k] is None]
    if missing:
        out["note"] = "อ่านไม่ได้: " + ", ".join(missing)
    elif not out["video_id"]:
        out["note"] = "ไม่พบ Video ID (แคปให้ครอบแถบ URL หรือดับเบิลคลิกใส่เอง)"
    return out


def merge_duplicates(records):
    """Merge screenshots of the same video (same ID; OCR may drop a char)."""
    merged = []
    for r in records:
        vid = (r.get("video_id") or "")[:8]
        same = next((m for m in merged if vid and (m.get("video_id") or "")[:8] == vid), None)
        if same is None:
            merged.append(dict(r))
            continue
        for k in ("duration_h", "peak", "avg", "title"):
            if not same.get(k) and r.get(k):
                same[k] = r[k]
        same["file"] = same["file"] + " + " + r["file"]
        same["note"] = "" if same.get("avg") is not None and same.get("duration_h") else same["note"]
    return merged


# ---------------------------------------------------------------- optimiser
def evaluate(lives, region, rules, method):
    hours = sum(l["duration_h"] for l in lives)
    if method == "weighted":
        acv = sum(l["avg"] * l["duration_h"] for l in lives) / hours
    else:
        acv = sum(l["avg"] for l in lives) / len(lives)
    _, rate, crystgin = tier_for(acv, region)
    paid_hours = min(hours, rules["max_hours"])
    # Over the max is fine: the submission form says to enter only the max (e.g. 20:00:00).
    valid = len(lives) >= rules["min_lives"] and hours >= rules["min_hours"]
    return {"lives": lives, "hours": hours, "acv": acv, "rate": rate,
            "crystgin": crystgin, "paid_hours": paid_hours,
            "pay": rate * paid_hours, "valid": valid,
            "over": max(0.0, hours - rules["max_hours"])}


def best_combos(lives, region="SEA", rules=None, method="weighted", top=5,
                max_size=None):
    """Try every combination of >= min_lives lives.

    Returns (strict, capped):
      strict – combos that obey every rule (min lives, min/max hours),
               best pay first.
      capped – best combos if hours over the max are cut down to the max
               instead of disqualifying (fallback to ask the team about).
    """
    rules = rules or DEFAULT_RULES
    lives = [l for l in lives if l.get("duration_h") and l.get("avg") is not None]
    n = len(lives)
    max_size = min(n, max_size or n)
    strict, capped = [], []
    for k in range(rules["min_lives"], max_size + 1):
        for combo in itertools.combinations(lives, k):
            r = evaluate(list(combo), region, rules, method)
            if r["hours"] < rules["min_hours"]:
                continue
            (strict if r["valid"] else capped).append(r)
    key = lambda r: (-r["pay"], -r["crystgin"], -r["acv"], r["over"], len(r["lives"]))
    strict.sort(key=key)
    capped.sort(key=key)
    return strict[:top], capped[:top]


# ---------------------------------------------------------------- game filter
DEFAULT_GAME_KEYWORDS = "Once Human, วันฮิวแมน"


def _norm(t):
    return re.sub(r"[\s#_\-.]+", "", (t or "").lower())


def game_match(text, keywords=DEFAULT_GAME_KEYWORDS):
    """True if the title / description / tags / caption mention the game,
    False if they don't, None when there is no text to judge (or no keywords)."""
    keys = [_norm(k) for k in (keywords or "").split(",") if _norm(k)]
    t = _norm(text)
    if not keys or not t:
        return None
    return any(k in t for k in keys)


# ---------------------------------------------------------------- game title (YouTube)
def _decode(s):
    import json as _j
    try:
        return _j.loads('"' + s + '"')
    except Exception:
        return s


def yt_game_title(video_id, timeout=10):
    """The 'Game title' you set in YouTube Studio, read from the public watch page
    (the Data API doesn't give it). Returns (title or None, page_was_read)."""
    import re as _re
    import urllib.request as _u
    req = _u.Request(f"https://www.youtube.com/watch?v={video_id}&hl=en&gl=US",
                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                              "Accept-Language": "en-US,en;q=0.8",
                              "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    try:
        with _u.urlopen(req, timeout=timeout) as r:
            page = r.read().decode("utf-8", "replace")
    except Exception:
        return None, False
    if "ytInitialData" not in page:
        return None, False
    for m in _re.finditer(r'"richMetadataRenderer":\{', page):
        chunk = page[m.end():m.end() + 1500]
        if '"style":"RICH_METADATA_RENDERER_STYLE_BOX_ART"' not in chunk and "BOX_ART" not in chunk:
            continue
        t = _re.search(r'"title":\{"simpleText":"((?:[^"\\]|\\.)*)"', chunk) or \
            _re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', chunk)
        if t:
            return _decode(t.group(1)), True
    return None, True


def yt_game_titles(video_ids, workers=6):
    """{video_id: (title or None, page_was_read)} for many videos at once."""
    from concurrent.futures import ThreadPoolExecutor
    ids = list(dict.fromkeys(video_ids))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return dict(zip(ids, ex.map(yt_game_title, ids)))


def judge_game(game_title, page_read, text, keywords):
    """True / False / None (can't tell).
    The Game title decides when it is set; otherwise the title / description / tags."""
    if game_title:
        return game_match(game_title, keywords)
    by_text = game_match(text, keywords)
    if by_text is False and not page_read:
        return None  # couldn't reach YouTube: don't untick on text alone
    return by_text
