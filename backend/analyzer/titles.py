"""Title scoring and basic thumbnail checks (public data only)."""
from __future__ import annotations

import io
import re
import urllib.request

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")


def score_title(title: str) -> dict:
    """Score one title 0-100 with reasons. Rules are published in docs/SCORING.md."""
    title = (title or "").strip()
    score = 50
    reasons = []
    n = len(title)
    if 30 <= n <= 70:
        score += 20; reasons.append(f"length {n} chars (30-70 ideal) +20")
    elif 20 <= n <= 90:
        score += 10; reasons.append(f"length {n} chars (ok) +10")
    else:
        score -= 10; reasons.append(f"length {n} chars (too short/long) -10")
    if re.search(r"\d", title):
        score += 8; reasons.append("has a number +8")
    if "?" in title:
        score += 7; reasons.append("has a question +7")
    caps = len(re.findall(r"[A-Z]", title))
    lower = len(re.findall(r"[a-z]", title))
    if caps >= 8 and caps > lower:
        score -= 12; reasons.append("mostly CAPS -12")
    if title.count("#") > 3:
        score -= 6; reasons.append("too many hashtags -6")
    if DEVANAGARI.search(title) and LATIN.search(title):
        score += 5; reasons.append("Hindi+English mix (search-friendly) +5")
    if not title:
        score = 0; reasons = ["empty title"]
    lang = ("mixed" if DEVANAGARI.search(title) and LATIN.search(title)
            else "hindi" if DEVANAGARI.search(title)
            else "english" if LATIN.search(title) else "other")
    return {"title": title, "score": max(0, min(100, score)),
            "length": n, "language": lang, "reasons": reasons}


def analyze_titles(titles: list[str]) -> dict:
    scored = [score_title(t) for t in titles if t]
    if not scored:
        return {"count": 0, "avg_score": None, "best": None, "worst": None, "items": []}
    scored_sorted = sorted(scored, key=lambda x: x["score"], reverse=True)
    return {
        "count": len(scored),
        "avg_score": round(sum(s["score"] for s in scored) / len(scored), 1),
        "best": scored_sorted[0],
        "worst": scored_sorted[-1],
        "items": scored,
    }


def check_thumbnail(video_id: str, timeout: int = 10) -> dict:
    """Basic public thumbnail checks. Degrades gracefully when blocked."""
    url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    out = {"video_id": video_id, "url": url, "ok": False}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        out["bytes"] = len(data)
        from PIL import Image, ImageStat
        img = Image.open(io.BytesIO(data)).convert("L")
        out["width"], out["height"] = img.size
        stat = ImageStat.Stat(img)
        out["brightness"] = round(stat.mean[0], 1)      # 0-255
        out["contrast"] = round(stat.stddev[0], 1)      # higher = punchier
        out["ok"] = True
        notes = []
        if out["brightness"] < 60:
            notes.append("thumbnail is dark; brighter thumbnails stand out in feed")
        if out["contrast"] < 35:
            notes.append("low contrast; bold subject/text may help")
        if out["width"] < 640:
            notes.append("low resolution thumbnail")
        out["notes"] = notes or ["brightness/contrast look fine (basic check only)"]
    except Exception as exc:  # network blocked etc. — never crash the audit
        out["error"] = f"thumbnail check unavailable: {type(exc).__name__}"
    return out
