"""Find the monthly 'YouTube Stream Form' link in the Once Human announcement.

Two ways, both within Discord's rules (no automating your user account):
1. Paste the announcement text: the link is picked out of it.
2. Follow the announcements channel into a channel of YOUR OWN server and add a
   bot you created there. The program reads that channel with the bot token.
"""
import json
import re
import urllib.request

LINK_RE = re.compile(r"https://(?:forms\.gle/[A-Za-z0-9]+|docs\.google\.com/forms/[^\s)>*]+)")


def find_youtube_form(text):
    """Return the form link on the 'YouTube Stream Form' line, or None."""
    text = text or ""
    for line in text.splitlines():
        if "youtube" in line.lower() and "form" in line.lower():
            m = LINK_RE.search(line)
            if m:
                return m.group(0)
    # the link may sit on the line after the label
    m = re.search(r"youtube[^\n]*form[^\n]*\n\s*(" + LINK_RE.pattern + ")", text, re.I)
    return m.group(1) if m else None


def fetch_from_channel(bot_token, channel_id, limit=30, timeout=10):
    """Read recent messages of a channel in your own server with your bot.
    Returns (link, message_time) of the newest message that has a YouTube form link."""
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages?limit={limit}",
        headers={"Authorization": f"Bot {bot_token.strip()}",
                 "User-Agent": "DiscordBot (https://github.com/MrSmitety-DEV/oh-ccv-calculator, 1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            msgs = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError("Bot token ไม่ถูกต้อง")
        if e.code in (403, 404):
            raise RuntimeError("บอทเข้าห้องนี้ไม่ได้ (เช็ค Channel ID และสิทธิ์ View Channel / Read Message History)")
        raise
    for m in msgs:  # newest first
        parts = [m.get("content", "")]
        for emb in m.get("embeds", []) or []:
            parts += [emb.get("title") or "", emb.get("description") or ""]
        link = find_youtube_form("\n".join(parts))
        if link:
            return link, m.get("timestamp", "")
    return None, None
