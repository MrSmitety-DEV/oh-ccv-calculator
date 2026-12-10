"""Fill the monthly Google Form (YouTube stream submission) from the program.

How it works
------------
Google Forms accepts "pre-filled" links: viewform?usp=pp_url&entry.<id>=<answer>.
The entry ids are read from the form page (FB_PUBLIC_LOAD_DATA_).

* If the form is public, the program reads the ids itself and opens the filled link.
* If the form needs a Google sign-in (forms limited to 1 response do), only your own
  browser can read it. Then a one-time bookmark ("bookmarklet") reads the questions on
  the open form page and hands them to the program on 127.0.0.1, which answers with a
  redirect to the same form, already filled in. You check it and press Submit yourself.
"""
import html
import itertools
import json
import re
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 47321
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) oh-ccv-calculator"}

# Bookmarklet (v2). On a normal form page it hands the questions to the program, which
# redirects back to a pre-filled link. On an "Edit your response" page (edit2=…) it opens a
# tiny popup from the program that posts the answers back, then types them into the page.
_BM_JS = r"""
(function(){try{
var d=window.FB_PUBLIC_LOAD_DATA_;
if(!d){alert('เปิดหน้า Google Form ก่อน แล้วค่อยกดปุ่มนี้');return}
var q=(d[1][1]||[]).filter(function(i){return i[4]&&i[4][0]}).map(function(i){
 return[i[1]||'',i[4][0][0],i[3],(i[4][0][1]||[]).map(function(o){return o[0]})]});
var base='http://127.0.0.1:__PORT__';
var form=location.href.split('#')[0];
var qs='f='+encodeURIComponent(form)+'&q='+encodeURIComponent(JSON.stringify(q));
if(form.indexOf('edit2=')<0){location.href=base+'/fill?'+qs;return}
function fill(params){
 var n=0;
 params.forEach(function(p){
  var eid=String(p[0]),val=p[1];
  var box=[].slice.call(document.querySelectorAll('[data-params]')).filter(function(e){
   return e.getAttribute('data-params').indexOf('[['+eid+',')>=0})[0];
  if(!box)return;
  var r=[].slice.call(box.querySelectorAll('[role=radio]')).filter(function(x){return x.getAttribute('data-value')===val})[0];
  if(r){if(r.getAttribute('aria-checked')!=='true')r.click();n++;return}
  var t=box.querySelector('textarea,input[type=text],input[type=url],input[type=email],input:not([type])');
  if(t){
   var proto=t.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
   Object.getOwnPropertyDescriptor(proto,'value').set.call(t,val);
   t.dispatchEvent(new Event('input',{bubbles:true}));
   t.dispatchEvent(new Event('change',{bubbles:true}));n++}
 });
 alert('CCV: กรอกให้แล้ว '+n+' ช่อง ตรวจแล้วกด Submit ได้เลย');
}
var w=window.open(base+'/answers?'+qs,'ccvfill','width=420,height=200');
if(!w){alert('เบราว์เซอร์บล็อกป๊อปอัป อนุญาตป๊อปอัปให้หน้านี้แล้วกดอีกครั้ง');return}
window.addEventListener('message',function h(ev){
 if(!ev.data||!ev.data.ccv)return;window.removeEventListener('message',h);
 if(ev.data.error){alert('CCV: '+ev.data.error);return}fill(ev.data.params)});
}catch(e){alert('CCV: '+e)}})()
"""
BOOKMARKLET = "javascript:" + " ".join(l.strip() for l in _BM_JS.strip().splitlines()).replace(
    "__PORT__", str(PORT))

PERM_CHOICES = {
    "yes": "Yes ได้รับแล้ว",
    "no_over": "No – ไลฟ์เกิน 20 ชม. เดือนนี้",
    "no_under": "No – ไลฟ์ไม่เกิน 20 ชม. เดือนนี้",
}


# ---------------------------------------------------------------- answers
def hms(hours):
    s = int(round(hours * 3600))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def build_answers(lives, drive_link, discord, region, perm, max_hours=20.0, avg_override=None):
    """Values for the form from the chosen set of lives (simple mean of the Averages,
    as the form asks: 'calculate the avg of your ACVs')."""
    avgs = [l["avg"] for l in lives]
    avg = sum(avgs) / len(avgs) if avgs else 0
    hours = sum(l["duration_h"] for l in lives)
    return {
        "discord": discord.strip(),
        "region": region,
        "screenshots": drive_link or "",
        "avg": avg_override if avg_override is not None else f"{avg:.1f}".rstrip("0").rstrip("."),
        "links": "\n".join(f"https://www.youtube.com/watch?v={l['video_id']}" for l in lives
                           if l.get("video_id")),
        "duration": hms(min(hours, max_hours)),
        "perm": perm,
    }


# ---------------------------------------------------------------- matching
def _pick(options, *needles, avoid=()):
    for o in options:
        lo = o.lower()
        if all(n in lo for n in needles) and not any(a in lo for a in avoid):
            return o
    return None


def _region_option(options, region):
    key = region.split(" ")[0]
    if key == "SEA":
        return _pick(options, "sea")
    want = "region ii" if key == "Ⅱ" else "region i"
    for o in options:
        if o.strip().lower() == want:
            return o
    return None


def match(questions, ans):
    """questions: [[title, entry_id, type, [options]]]. Returns (params, unmatched titles)."""
    params, missed = [], []
    for title, eid, qtype, opts in questions:
        t = (title or "").lower()
        val = None
        if "discord" in t:
            val = ans["discord"]
        elif "guideline" in t or "read through" in t:
            val = _pick(opts, "yes")
        elif "region" in t and opts:
            val = _region_option(opts, ans["region"])
        elif ("average" in t or "ccv" in t or "acv" in t) and not opts:
            val = ans["avg"]
        elif "screenshot" in t and not opts:
            val = ans["screenshots"]
        elif "link" in t and not opts:
            val = ans["links"]
        elif ("duration" in t or "hours" in t) and not opts:
            val = ans["duration"]
        elif "perm" in t and opts:
            p = ans.get("perm", "yes")
            if p == "yes":
                val = _pick(opts, "yes")
            elif p == "no_over":
                val = _pick(opts, "no", "longer", avoid=("not",))
            else:
                val = _pick(opts, "no", "not")
        if val:
            params.append((f"entry.{eid}", val))
        else:
            missed.append(title)
    return params, missed


def prefill_url(form_url, params):
    """Pre-filled link. Keeps edit2=… so an 'Edit your response' link stays in edit mode."""
    edit = urllib.parse.parse_qs(urllib.parse.urlparse(form_url).query).get("edit2")
    base = re.sub(r"/(viewform|formResponse|edit).*$", "", form_url.split("?")[0])
    base = base.rstrip("/") + "/viewform"
    extra = [("edit2", edit[0])] if edit else [("usp", "pp_url")]
    return base + "?" + urllib.parse.urlencode(extra + list(params), quote_via=urllib.parse.quote)


# ---------------------------------------------------------------- reading a public form
def fetch_questions(form_url, timeout=10):
    """Return questions list, or None if the form needs sign-in / can't be read."""
    url = form_url.split("?")[0]
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            final, page = r.geturl(), r.read().decode("utf-8", "replace")
    except Exception:
        return None
    if "accounts.google.com" in final or "FB_PUBLIC_LOAD_DATA_" not in page:
        return None
    m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(.*?);\s*</script>", page, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except Exception:
        return None
    out = []
    for it in data[1][1] or []:
        if len(it) > 4 and it[4]:
            e = it[4][0]
            out.append([it[1] or "", e[0], it[3], [o[0] for o in (e[1] or [])]])
    return out


# ---------------------------------------------------------------- local bridge
class Bridge:
    """Tiny local web server the bookmarklet talks to."""

    def __init__(self, get_answers, on_filled):
        self.get_answers, self.on_filled = get_answers, on_filled
        self.server = None

    def start(self):
        if self.server:
            return True
        bridge = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _page(self, code, body):
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(("<html><body style='font-family:Tahoma;background:#0B0D0F;color:#E8EAED;"
                                  "padding:40px'>" + body + "</body></html>").encode("utf-8"))

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == "/ping":
                    return self._page(200, "ok")
                if u.path not in ("/fill", "/answers"):
                    return self._page(404, "not found")
                qs = urllib.parse.parse_qs(u.query)
                form = (qs.get("f") or [""])[0]
                if not form.startswith("https://docs.google.com/forms/"):
                    return self._page(400, "ลิงก์ฟอร์มไม่ถูกต้อง")
                ans = bridge.get_answers()
                if not ans and u.path == "/answers":
                    return self._page(200, "<script>window.opener&&window.opener.postMessage({ccv:1,error:"
                                           "'ยังไม่มีข้อมูลจากโปรแกรม เปิด CCV Calculator แล้วกด กรอกฟอร์ม ก่อน'},"
                                           "'https://docs.google.com');setTimeout(function(){window.close()},400)</script>")
                if not ans:
                    return self._page(200, "<h2>ยังไม่มีข้อมูลจากโปรแกรม</h2>"
                                           "<p>เปิด CCV Calculator แล้วกด <b>กรอกฟอร์ม</b> ก่อน จากนั้นกลับมากด bookmark อีกครั้ง</p>")
                try:
                    questions = json.loads((qs.get("q") or ["[]"])[0])
                except Exception:
                    return self._page(400, "อ่านคำถามในฟอร์มไม่ได้")
                params, missed = match(questions, ans)
                if u.path == "/answers":  # edit mode: post answers back to the form tab
                    bridge.on_filled(len(params), missed)
                    data = {"ccv": 1, "params": [[k.split(".", 1)[1], v] for k, v in params],
                            "missed": missed}
                    return self._page(200, "<p>CCV: ส่งคำตอบให้ฟอร์มแล้ว หน้านี้จะปิดเอง</p><script>"
                                      f"window.opener&&window.opener.postMessage({json.dumps(data, ensure_ascii=False)},"
                                      "'https://docs.google.com');setTimeout(function(){window.close()},400)</script>")
                url = prefill_url(form, params)
                bridge.on_filled(len(params), missed)
                self.send_response(302)
                self.send_header("Location", url)
                self.end_headers()

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", PORT), H)
        except OSError:
            self.server = None
            return False
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server = None


# ---------------------------------------------------------------- YouTube id check
AMBIG = {"l": "lI1", "I": "Il1", "1": "1lI", "O": "O0", "0": "0O"}


def video_exists(vid, timeout=6):
    url = ("https://www.youtube.com/oembed?format=json&url=" +
           urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}", safe=""))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def resolve_video_id(vid):
    """OCR may confuse l/I/1 and O/0. Try the id as read, then those swaps.
    Returns (id, ok)."""
    if not vid:
        return vid, False
    if len(vid) == 11 and video_exists(vid):
        return vid, True
    slots = [i for i, ch in enumerate(vid) if ch in AMBIG]
    if len(vid) == 11 and 0 < len(slots) <= 5:
        for combo in itertools.product(*[AMBIG[vid[i]] for i in slots]):
            cand = list(vid)
            for i, ch in zip(slots, combo):
                cand[i] = ch
            cand = "".join(cand)
            if cand != vid and video_exists(cand):
                return cand, True
    return vid, False


def page_escape(s):
    return html.escape(s or "")
