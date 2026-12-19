#!/usr/bin/env python3
"""
YouTube Channel Analyzer — bina API key ke, sirf public data se.

Usage:
    python analyze.py @PawanKosh
    python analyze.py https://www.youtube.com/@PawanKosh --videos 30 --lang hi
    python analyze.py @SomeChannel --lang en --out reports/

Output:
    report.md, report.html (phone-friendly) + console summary.

Data source: yt-dlp (public pages). No login, no API key.
"""

from __future__ import annotations

import argparse
import logging
import html
import math
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None
from pathlib import Path

log = logging.getLogger(__name__)

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    sys.exit("yt-dlp nahi mila. Pehle chalao:  pip install -r requirements.txt")


# --------------------------------------------------------------------------- #
# Chhote helpers
# --------------------------------------------------------------------------- #

def _indian_group(int_part: str) -> str:
    """1234567 -> 12,34,567 (Indian digit grouping)."""
    sign = ""
    if int_part.startswith("-"):
        sign, int_part = "-", int_part[1:]
    if len(int_part) <= 3:
        return sign + int_part
    head, tail = int_part[:-3], int_part[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return sign + ",".join(parts + [tail])


def fmt(n) -> str:
    """12345 -> 12,345 ; 123456 -> 1.23 lakh ; None -> '—'"""
    if n is None:
        return "—"
    try:
        n = float(n)
    except (TypeError, ValueError):
        return str(n)
    if math.isnan(n):
        return "—"
    if abs(n) >= 10_000_000:
        return f"{n / 10_000_000:.2f} crore"
    if abs(n) >= 100_000:
        return f"{n / 100_000:.2f} lakh"
    if n == int(n):
        return _indian_group(str(int(n)))
    whole, _, frac = f"{n:.1f}".partition(".")
    return f"{_indian_group(whole)}.{frac}"


def safe_mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def safe_median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def parse_tz(name: str | None):
    """Timezone name/offset -> tzinfo. Default Asia/Kolkata (IST, UTC+5:30).

    Accepts IANA names (Asia/Kolkata, UTC, America/New_York) or fixed
    offsets like +05:30 / -04:00. Unknown names fall back to IST.
    """
    name = (name or "Asia/Kolkata").strip()
    m = re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", name)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(m.group(2)),
                                         minutes=int(m.group(3) or 0)), name)
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:
            log.warning("Unknown timezone %r, using Asia/Kolkata", name)
    if name.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    return timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")


def consistency_score(max_gap_days: float, cv: float = 0.0) -> float:
    """Smooth consistency score: no cliffs.

    Piecewise-linear through anchors (gap days -> score):
    0->98, 2->95, 7->80, 14->62, 30->42, 90->25, 180->10, then flat 10.
    A 1-day change in the longest gap moves the score by at most ~3
    points. Minus a gradual variation penalty: min(cv*8, 15).
    """
    anchors = [(0, 98), (2, 95), (7, 80), (14, 62), (30, 42), (90, 25),
               (180, 10)]
    g = max(float(max_gap_days), 0.0)
    if g >= anchors[-1][0]:
        base = float(anchors[-1][1])
    else:
        base = float(anchors[-1][1])
        for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
            if x0 <= g <= x1:
                base = y0 + (y1 - y0) * (g - x0) / (x1 - x0)
                break
    return clamp(base - min(max(cv, 0.0) * 8, 15))


def normalize_channel_url(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        # /videos, /shorts, /about jaisi suffix hata do
        raw = re.sub(r"/(videos|shorts|streams|playlists|community|about|featured)/?$", "", raw)
        return raw.rstrip("/")
    if raw.startswith("@"):
        return f"https://www.youtube.com/{raw}"
    if re.fullmatch(r"UC[\w-]{22}", raw):
        return f"https://www.youtube.com/channel/{raw}"
    # sirf naam diya hai to handle maan lo
    return f"https://www.youtube.com/@{raw.lstrip('@')}"


# --------------------------------------------------------------------------- #
# Data lana (yt-dlp)
# --------------------------------------------------------------------------- #

def _ydl(flat: bool) -> "yt_dlp.YoutubeDL":
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": True,
        "socket_timeout": 30,
    }
    if flat:
        opts["extract_flat"] = True
    return yt_dlp.YoutubeDL(opts)


def fetch_tab_result(channel_url: str, tab: str,
                     limit: int) -> tuple[list[dict], str | None]:
    """Ek tab ki flat list + error reason (None agar sab theek).

    Errors are logged and returned, never silently swallowed, so the
    caller can tell the user *why* a tab came back empty.
    """
    url = f"{channel_url}/{tab}" if tab else channel_url
    try:
        with _ydl(flat=True) as ydl:
            ydl.params["playlistend"] = limit
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        log.warning("fetch_tab %s failed: %s", url, exc)
        return [], f"{tab or 'channel'} tab: {exc}"
    if not info:
        log.warning("fetch_tab %s returned no info", url)
        return [], f"{tab or 'channel'} tab: no data returned"
    entries = []
    for e in info.get("entries") or []:
        if not e or not e.get("id"):
            continue
        entries.append(
            {
                "id": e["id"],
                "title": e.get("title") or "",
                "view_count": e.get("view_count"),
                "duration": e.get("duration"),
                # Tab membership is the truth for Shorts detection;
                # None = unknown (fallback listing), duration decides then.
                "is_short_tab": (True if tab == "shorts"
                                 else False if tab == "videos" else None),
                "timestamp": e.get("timestamp"),
                "like_count": e.get("like_count"),
            }
        )
    return entries, None


def fetch_tab(channel_url: str, tab: str, limit: int) -> list[dict]:
    entries, _err = fetch_tab_result(channel_url, tab, limit)
    return entries


def enrich_one(video_id: str) -> dict:
    """Ek video ki poori public jaankari (timestamp, likes, subscribers)."""
    try:
        with _ydl(flat=False) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False
            )
    except Exception as exc:
        log.warning("enrich %s failed: %s", video_id, exc)
        return {"_error": str(exc)}
    if not info:
        return {}
    return {
        "timestamp": info.get("timestamp"),
        "like_count": info.get("like_count"),
        "view_count": info.get("view_count"),
        "duration": info.get("duration"),
        "channel": info.get("channel"),
        "channel_follower_count": info.get("channel_follower_count"),
        "tags": info.get("tags") or [],
        "description": (info.get("description") or "")[:500],
    }


def fetch_channel(channel_url: str, limit: int, enrich: bool = True) -> dict:
    # Pehle dono tab ki flat list (tez hai). Errors jama karo, chhupao mat.
    fetch_errors: list[str] = []
    long_videos, err = fetch_tab_result(channel_url, "videos", limit)
    if err:
        fetch_errors.append(err)
    shorts, err = fetch_tab_result(channel_url, "shorts", limit)
    if err:
        fetch_errors.append(err)

    # Agar dono khaali hain to seedha channel page try karo
    if not long_videos and not shorts:
        fallback, err = fetch_tab_result(channel_url, "", limit)
        if err:
            fetch_errors.append(err)
        # entries tab-playlists bhi ho sakti hain; sirf video id wale lo
        long_videos = [v for v in fallback if len(str(v["id"])) == 11]

    # Merge + dedupe (Shorts tab wali pehchan jeetegi)
    by_id: dict[str, dict] = {}
    for v in long_videos + shorts:
        if v["id"] in by_id:
            old = by_id[v["id"]]["is_short_tab"]
            by_id[v["id"]]["is_short_tab"] = True if (old or v["is_short_tab"]) else old
            # flat tab data reuse: jo field khaali hai woh dusre tab se bharo
            for k, val in v.items():
                if by_id[v["id"]].get(k) is None and val is not None:
                    by_id[v["id"]][k] = val
        else:
            by_id[v["id"]] = dict(v)
    videos = list(by_id.values())

    channel_name = None
    subscribers = None
    enrich_errors: list[str] = []

    if enrich and videos:
        # Kam requests: enrich sirf `limit` video tak (pehle 2x tha).
        # Dono tab se baari-baari lo taaki Shorts aur lambe dono aayein.
        cap = max(1, limit)
        ordered, seen = [], set()
        pools = [[v for v in videos if v.get("is_short_tab") is not True],
                 [v for v in videos if v.get("is_short_tab") is True]]
        while len(ordered) < min(cap, len(videos)) and any(pools):
            for pool in pools:
                while pool and pool[0]["id"] in seen:
                    pool.pop(0)
                if pool and len(ordered) < cap:
                    v = pool.pop(0)
                    seen.add(v["id"])
                    ordered.append(v)
        targets = ordered
        with ThreadPoolExecutor(max_workers=8) as pool:
            details = list(pool.map(lambda v: enrich_one(v["id"]), targets))
        for v, d in zip(targets, details):
            if not d:
                continue
            if d.get("_error"):
                enrich_errors.append(d["_error"])
                continue
            for key in ("timestamp", "like_count", "view_count", "duration"):
                if d.get(key) is not None:
                    v[key] = d[key]
            v["tags"] = d.get("tags") or []
            if d.get("channel"):
                channel_name = d["channel"]
            if d.get("channel_follower_count") is not None:
                subscribers = d["channel_follower_count"]
        if enrich_errors:
            log.warning("%d/%d enrich calls failed, first: %s",
                        len(enrich_errors), len(targets), enrich_errors[0])

    # Short pehchan: /shorts tab membership hi sach hai. Duration sirf tab
    # dekho jab tab pata na ho (fallback listing) — 60s se chhota lambe-tab
    # wala video Short nahi ban jayega.
    for v in videos:
        if v.get("is_short_tab") is not None:
            v["is_short"] = bool(v["is_short_tab"])
        else:
            v["is_short"] = bool(v.get("duration") is not None
                                 and v["duration"] <= 60)
        v.setdefault("tags", [])

    # Timestamp ke hisaab se naye pehle; jinke paas timestamp nahi, wo peeche
    videos.sort(key=lambda v: v.get("timestamp") or 0, reverse=True)

    return {
        "url": channel_url,
        "name": channel_name,
        "subscribers": subscribers,
        "videos": videos[:limit] if limit else videos,
        "total_long_found": len(long_videos),
        "total_shorts_found": len(shorts),
        "fetch_errors": fetch_errors,
        "enrich_error_count": len(enrich_errors),
        "enrich_error_sample": enrich_errors[0] if enrich_errors else None,
    }


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "with", "on",
    "hai", "ka", "ki", "ke", "me", "mein", "aur", "se", "ko", "par",
    "video", "videos", "shorts", "youtube", "full", "new",
}


def analyze(data: dict, tz: str | None = None) -> dict:
    videos = data["videos"]
    subs = data.get("subscribers")
    tzinfo = parse_tz(tz)
    tz_name = tz or "Asia/Kolkata"
    now = datetime.now(timezone.utc).timestamp()

    views = [v["view_count"] for v in videos if v.get("view_count") is not None]
    likes = [v["like_count"] for v in videos if v.get("like_count") is not None]
    stamps = sorted([v["timestamp"] for v in videos if v.get("timestamp")])

    shorts = [v for v in videos if v["is_short"]]
    longs = [v for v in videos if not v["is_short"]]
    short_views = [v["view_count"] for v in shorts if v.get("view_count") is not None]
    long_views = [v["view_count"] for v in longs if v.get("view_count") is not None]

    # Upload frequency
    videos_per_week = None
    gaps_days: list[float] = []
    last_upload_days = None
    if len(stamps) >= 2:
        # Sirf taaza uploads par hisaab (purane saalon ke gap channel ki
        # aaj ki haalat nahi dikhate). Pehle pichhle 90 din ki khidki,
        # usme kam upload hon to aakhri 20.
        window = [t for t in stamps if now - t <= 90 * 86400]
        recent_stamps = window if len(window) >= 3 else stamps[-20:]
        span_days = max((recent_stamps[-1] - recent_stamps[0]) / 86400, 0.01)
        videos_per_week = (len(recent_stamps) - 1) / span_days * 7
        gaps_days = [(b - a) / 86400 for a, b in zip(recent_stamps, recent_stamps[1:])]
    if stamps:
        last_upload_days = (now - stamps[-1]) / 86400

    # Best day / time — chune hue timezone me (default IST), UTC me nahi.
    # Daava sirf tab jab us din >=4 video hon; warna "data abhi kam hai".
    day_counter: Counter = Counter()
    hour_counter: Counter = Counter()
    day_vpd: dict[int, list] = {}
    for v in videos:
        if v.get("timestamp"):
            dt = datetime.fromtimestamp(v["timestamp"], tz=tzinfo)
            day_counter[dt.weekday()] += 1
            hour_counter[dt.hour] += 1
            if v.get("view_count") is not None:
                age = max((now - v["timestamp"]) / 86400, 0.5)
                day_vpd.setdefault(dt.weekday(), []).append(
                    v["view_count"] / age)
    best_day = None
    best_day_videos = 0
    best_day_note = None
    candidates = {d: safe_median(xs) for d, xs in day_vpd.items()
                  if len(xs) >= 4}
    if candidates:
        best_day = max(candidates, key=lambda d: candidates[d] or 0)
        best_day_videos = len(day_vpd[best_day])
    elif day_vpd:
        best_day_note = ("data abhi kam hai — kisi din 4 video nahi hue, "
                         "isliye best day ka daava nahi kiya gaya")

    # Growth: taaza 10 vs usse pehle ke 10 — MEDIAN se (ek viral video
    # poora hisaab nahi bigaadta), aur views/day se (umar ka hisaab).
    dated = [v for v in videos if v.get("timestamp") and v.get("view_count") is not None]
    recent10 = [v["view_count"] for v in dated[:10]]
    prev10 = [v["view_count"] for v in dated[10:20]]
    growth_pct = None
    if recent10 and prev10 and safe_median(prev10):
        growth_pct = ((safe_median(recent10) - safe_median(prev10))
                      / safe_median(prev10) * 100)
    def _vpd(vs):
        return [v["view_count"] / max((now - v["timestamp"]) / 86400, 0.5)
                for v in vs]
    recent_vpd, prev_vpd = _vpd(dated[:10]), _vpd(dated[10:20])
    growth_vpd_pct = None
    if recent_vpd and prev_vpd and safe_median(prev_vpd):
        growth_vpd_pct = ((safe_median(recent_vpd) - safe_median(prev_vpd))
                          / safe_median(prev_vpd) * 100)

    # Title analysis
    titles = [v["title"] for v in videos if v["title"]]
    title_lens = [len(t) for t in titles]
    with_number = sum(1 for t in titles if re.search(r"\d", t))
    with_question = sum(1 for t in titles if "?" in t)
    with_hashtag = sum(1 for t in titles if "#" in t)
    hindi_titles = sum(1 for t in titles if DEVANAGARI.search(t) and not LATIN.search(t))
    english_titles = sum(1 for t in titles if LATIN.search(t) and not DEVANAGARI.search(t))
    mixed_titles = sum(1 for t in titles if DEVANAGARI.search(t) and LATIN.search(t))
    caps_titles = sum(
        1 for t in titles
        if len(re.findall(r"[A-Z]", t)) >= 8 and len(re.findall(r"[A-Z]", t)) > len(re.findall(r"[a-z]", t))
    )
    word_counter: Counter = Counter()
    for t in titles:
        for w in re.findall(r"[\w\u0900-\u097F]+", t.lower()):
            if len(w) > 2 and w not in STOPWORDS and not w.isdigit():
                word_counter[w] += 1
    repeated_words = [(w, c) for w, c in word_counter.most_common(10) if c >= 3]

    numbered_views = [v["view_count"] for v in videos
                      if v.get("view_count") is not None
                      and re.search(r"\d", v.get("title") or "")]
    unnumbered_views = [v["view_count"] for v in videos
                        if v.get("view_count") is not None
                        and not re.search(r"\d", v.get("title") or "")]
    top_video = max(videos, key=lambda v: v.get("view_count") or -1, default=None)
    bottom_video = min(
        [v for v in videos if v.get("view_count") is not None],
        key=lambda v: v["view_count"], default=None,
    )

    # ---- Scores (0-100) -------------------------------------------------- #
    # Missing data -> component None ("—"), default 50 NAHI. Overall sirf
    # uplabdh components ke weights ko renormalize karke banta hai.
    # Activity: kitna taaza + kitni baar upload (timestamp chahiye)
    activity = None
    if last_upload_days is not None:
        activity = 50.0
        if last_upload_days <= 2:
            activity += 30
        elif last_upload_days <= 7:
            activity += 20
        elif last_upload_days <= 30:
            activity += 5
        elif last_upload_days <= 90:
            activity -= 20
        else:
            activity -= 40
        if videos_per_week is not None:
            if videos_per_week >= 7:
                activity += 20
            elif videos_per_week >= 3:
                activity += 15
            elif videos_per_week >= 1:
                activity += 8
            elif videos_per_week < 0.25:
                activity -= 15
        activity = clamp(activity)

    # Consistency: smooth formula, koi cliff nahi (consistency_score dekho).
    # Kam se kam 3 gap chahiye, warna data kam hai -> None.
    consistency = None
    if len(gaps_days) >= 3 and safe_mean(gaps_days):
        cv = statistics.pstdev(gaps_days) / safe_mean(gaps_days)
        consistency = consistency_score(max(gaps_days), cv)

    # Packaging: title ki lambai, number/sawaal, dohraav
    packaging = None
    if title_lens:
        packaging = 50.0
        avg_len = safe_mean(title_lens)
        if 30 <= avg_len <= 70:
            packaging += 20
        elif 20 <= avg_len <= 90:
            packaging += 10
        else:
            packaging -= 10
        n = len(titles)
        if with_number / n >= 0.2:
            packaging += 8
        if with_question / n >= 0.1:
            packaging += 7
        if caps_titles / n > 0.3:
            packaging -= 10
        if repeated_words and repeated_words[0][1] >= max(5, n * 0.5):
            packaging -= 12  # ek hi shabd har title me
        if hindi_titles and english_titles == 0 and mixed_titles == 0:
            packaging -= 5  # sirf Hindi title, English search me kam dikhega
        packaging = clamp(packaging)

    # Performance: views vs subscribers + growth (median views/day)
    avg_views = safe_mean(views)
    views_per_sub = (avg_views / subs) if (avg_views is not None and subs) else None
    growth_for_score = growth_vpd_pct if growth_vpd_pct is not None else growth_pct
    performance = None
    if views_per_sub is not None or growth_for_score is not None:
        performance = 50.0
        if views_per_sub is not None:
            # 100 se kam subscribers par ye anupaat matlab nahi rakhta:
            # bonus aadha, aur taareef wali salah band (suggestions me).
            bonus_scale = 0.5 if (subs or 0) < 100 else 1.0
            if views_per_sub >= 1:
                performance += 35 * bonus_scale
            elif views_per_sub >= 0.3:
                performance += 25 * bonus_scale
            elif views_per_sub >= 0.1:
                performance += 12 * bonus_scale
            elif views_per_sub < 0.02:
                performance -= 15
        if growth_for_score is not None:
            if growth_for_score >= 50:
                performance += 15
            elif growth_for_score >= 10:
                performance += 8
            elif growth_for_score <= -50:
                performance -= 15
            elif growth_for_score <= -10:
                performance -= 8
        performance = clamp(performance)

    components = {"activity": (activity, 0.25),
                  "consistency": (consistency, 0.20),
                  "packaging": (packaging, 0.25),
                  "performance": (performance, 0.30)}
    available = {k: (v, w) for k, (v, w) in components.items() if v is not None}
    missing_components = [k for k, (v, _w) in components.items() if v is None]
    if available:
        total_w = sum(w for _v, w in available.values())
        overall = round(sum(v * w for v, w in available.values()) / total_w)
        grade = (
            "A+" if overall >= 90 else "A" if overall >= 80 else
            "B" if overall >= 65 else "C" if overall >= 50 else
            "D" if overall >= 35 else "E"
        )
    else:
        overall, grade = None, "—"

    return {
        "subs": subs,
        "n_videos": len(videos),
        "n_shorts": len(shorts),
        "n_longs": len(longs),
        "avg_views": avg_views,
        "median_views": safe_median(views),
        "max_views": max(views) if views else None,
        "min_views": min(views) if views else None,
        "avg_likes": safe_mean(likes),
        "views_per_sub": views_per_sub,
        "short_avg_views": safe_mean(short_views),
        "long_avg_views": safe_mean(long_views),
        "videos_per_week": videos_per_week,
        "avg_gap_days": safe_mean(gaps_days),
        "max_gap_days": max(gaps_days) if gaps_days else None,
        "last_upload_days": last_upload_days,
        "best_day": best_day,
        "best_day_videos": best_day_videos,
        "best_day_note": best_day_note,
        "timezone": tz_name,
        "day_counter": day_counter,
        "hour_counter": hour_counter,
        "growth_pct": growth_pct,
        "growth_views_per_day_pct": growth_vpd_pct,
        "numbered_median_views": safe_median(numbered_views),
        "unnumbered_median_views": safe_median(unnumbered_views),
        "n_numbered_with_views": len(numbered_views),
        "n_unnumbered_with_views": len(unnumbered_views),
        "missing_components": missing_components,
        "recent10_avg": safe_mean(recent10),
        "prev10_avg": safe_mean(prev10),
        "avg_title_len": safe_mean(title_lens),
        "with_number": with_number,
        "with_question": with_question,
        "with_hashtag": with_hashtag,
        "hindi_titles": hindi_titles,
        "english_titles": english_titles,
        "mixed_titles": mixed_titles,
        "caps_titles": caps_titles,
        "n_titles": len(titles),
        "repeated_words": repeated_words,
        "top_video": top_video,
        "bottom_video": bottom_video,
        "scores": {
            "activity": round(activity) if activity is not None else None,
            "consistency": round(consistency) if consistency is not None else None,
            "packaging": round(packaging) if packaging is not None else None,
            "performance": round(performance) if performance is not None else None,
            "overall": overall,
            "grade": grade,
        },
    }


# --------------------------------------------------------------------------- #
# Suggestions — har salah ke peeche ek measured number
# --------------------------------------------------------------------------- #

DAYS_HI = ["Somvaar", "Mangalvaar", "Budhvaar", "Guruvaar", "Shukravaar", "Shanivaar", "Ravivaar"]
DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


DATA_LABEL = {"hi": "[आपके data से]", "en": "[From your data]"}
TIP_LABEL = {"hi": "[आम सलाह]", "en": "[General tip]"}


def suggestions(a: dict, lang: str) -> list[str]:
    """Har salah par label: aapke data se hai ya aam salah hai."""
    hi = lang == "hi"
    out: list[str] = []
    tips: list[str] = []  # aam salah, data-backed nahi
    n = max(a["n_titles"], 1)

    # Activity / gap
    if a["last_upload_days"] is not None and a["last_upload_days"] > 14:
        out.append(
            f"Aakhri upload {a['last_upload_days']:.0f} din pehle hua tha. "
            "Itna lamba gap algorithm ko channel 'soya hua' dikhata hai — "
            "hafte me kam se kam 2-3 upload ka fixed din pakdo."
            if hi else
            f"Last upload was {a['last_upload_days']:.0f} days ago. Long gaps make the "
            "channel look dormant — fix 2-3 upload days per week."
        )
    if a["max_gap_days"] and a["avg_gap_days"] and a["max_gap_days"] > a["avg_gap_days"] * 4 and a["max_gap_days"] > 10:
        out.append(
            f"Sabse lamba gap {a['max_gap_days']:.0f} din ka raha, jabki aam gap "
            f"{a['avg_gap_days']:.1f} din hai. Batch me video bana kar schedule kar do, "
            "taaki beech me khaali din na aaye."
            if hi else
            f"Longest gap was {a['max_gap_days']:.0f} days vs an average gap of "
            f"{a['avg_gap_days']:.1f} days. Batch-record and schedule uploads."
        )
    if a["videos_per_week"] is not None and a["videos_per_week"] < 1:
        out.append(
            f"Upload speed sirf {a['videos_per_week']:.1f} video/hafte hai. "
            "Naye channel ko hafte me 3+ upload chahiye taaki YouTube ko samajh aaye "
            "ki channel kis ke liye hai."
            if hi else
            f"Upload rate is only {a['videos_per_week']:.1f} videos/week. "
            "Aim for 3+ per week so YouTube learns your audience."
        )

    # Shorts vs long
    if a["n_shorts"] == 0 and a["n_videos"] >= 5:
        out.append(
            f"Jaache gaye {a['n_videos']} video me ek bhi Short nahi hai. "
            "Shorts naye logo tak pahuchne ka sabse tez raasta hai — har lambe video se "
            "1-2 Shorts kaato, shuruaat seedha main line se karo."
            if hi else
            f"None of the {a['n_videos']} videos checked is a Short. Shorts are the "
            "fastest discovery path — cut 1-2 Shorts from every long video."
        )
    if a["short_avg_views"] is not None and a["long_avg_views"]:
        ratio = a["short_avg_views"] / a["long_avg_views"] if a["long_avg_views"] else 0
        if ratio >= 2:
            out.append(
                f"Shorts ke average views ({fmt(a['short_avg_views'])}) lambe video "
                f"({fmt(a['long_avg_views'])}) se {ratio:.1f} guna zyada hain. "
                "Shorts ki sankhya badhao aur unke end me lambe video ki taraf ishara karo."
                if hi else
                f"Shorts average {fmt(a['short_avg_views'])} views vs {fmt(a['long_avg_views'])} "
                f"for long videos ({ratio:.1f}x). Make more Shorts and point viewers to long videos."
            )
        elif ratio <= 0.5 and a["n_shorts"] >= 3:
            out.append(
                f"Shorts ke average views ({fmt(a['short_avg_views'])}) lambe video "
                f"({fmt(a['long_avg_views'])}) se aadhe se bhi kam hain. Short ke pehle "
                "2 second me main baat rakho, sirf dhun/intro chalega to log scroll kar denge."
                if hi else
                f"Shorts average {fmt(a['short_avg_views'])} views, under half of long videos "
                f"({fmt(a['long_avg_views'])}). Put the main hook in the first 2 seconds."
            )

    # Views vs subscribers
    if a["views_per_sub"] is not None and a["views_per_sub"] < 0.05 and (a["subs"] or 0) >= 100:
        out.append(
            f"Average views ({fmt(a['avg_views'])}) subscribers ({fmt(a['subs'])}) ke "
            f"sirf {a['views_per_sub'] * 100:.1f}% hain. Matlab purane subscribers bhi "
            "nahi dekh rahe — title/thumbnail me saaf fayda dikhao, aur community post se yaad dilao."
            if hi else
            f"Average views ({fmt(a['avg_views'])}) are only {a['views_per_sub'] * 100:.1f}% of "
            f"subscribers ({fmt(a['subs'])}). Even existing subscribers are not clicking — "
            "make the title/thumbnail benefit clearer."
        )
    if (a["views_per_sub"] is not None and a["views_per_sub"] >= 1
            and (a["subs"] or 0) >= 100):
        out.append(
            f"Average views ({fmt(a['avg_views'])}) subscribers ({fmt(a['subs'])}) se zyada hain — "
            "ye achha signal hai, video naye logo tak ja raha hai. Jo topic sabse zyada chala, "
            "usi par series banao."
            if hi else
            f"Average views ({fmt(a['avg_views'])}) exceed subscribers ({fmt(a['subs'])}) — "
            "videos reach new viewers. Build a series around the best topic."
        )

    if (a["views_per_sub"] is not None and a["views_per_sub"] >= 1
            and (a["subs"] or 0) < 100):
        tips.append(
            f"Views subscribers ({fmt(a['subs'])}) se zyada dikh rahe hain, par "
            "100 se kam subscribers par ye anupaat chhote sample ka khel hai — "
            "ise safalta ka saboot mat mano, pehle 100 subscribers paar karo."
            if hi else
            f"Views look higher than subscribers ({fmt(a['subs'])}), but under "
            "100 subscribers that ratio is a small-sample effect — do not "
            "read it as proof yet; cross 100 subscribers first."
        )

    # Growth (median views/day par aadharit)
    if a["growth_pct"] is not None and a["growth_pct"] <= -30:
        out.append(
            f"Taaza 10 video ke average views ({fmt(a['recent10_avg'])}) pehle ke 10 "
            f"({fmt(a['prev10_avg'])}) se {abs(a['growth_pct']):.0f}% gir gaye hain. "
            "Dhyaan do: naye video ko views jama karne ka samay kam mila hota hai, ""isliye ye girawat kuch had tak aam hai. Phir bhi jo purana video sabse "
            "zyada chala tha, usi style/topic ko dohrao."
            if hi else
            f"Latest 10 videos average {fmt(a['recent10_avg'])} views, down "
            f"{abs(a['growth_pct']):.0f}% from the previous 10 ({fmt(a['prev10_avg'])}). "
            "Note: newer videos have had less time to collect views, so some drop is ""normal. Still, repeat the style/topic of your best video."
        )
    if a["growth_pct"] is not None and a["growth_pct"] >= 30:
        out.append(
            f"Taaza 10 video ke average views ({fmt(a['recent10_avg'])}) pehle ke 10 "
            f"({fmt(a['prev10_avg'])}) se {a['growth_pct']:.0f}% badhe hain — sahi disha hai, "
            "yahi format aur topic jaari rakho, beech me badlo mat."
            if hi else
            f"Latest 10 videos average {fmt(a['recent10_avg'])} views, up {a['growth_pct']:.0f}% "
            f"from the previous 10 ({fmt(a['prev10_avg'])}). Keep this format going."
        )

    # Titles
    if a["avg_title_len"] is not None and a["avg_title_len"] > 80:
        out.append(
            f"Title ki average lambai {a['avg_title_len']:.0f} akshar hai — phone par "
            "aadha title kat jata hai. Main baat pehle 40 akshar me rakho, kul 70 se kam."
            if hi else
            f"Titles average {a['avg_title_len']:.0f} characters — half gets cut on phones. "
            "Put the hook in the first 40 characters, keep titles under 70."
        )
    if a["avg_title_len"] is not None and a["avg_title_len"] < 25 and a["n_titles"] >= 5:
        out.append(
            f"Title bahut chhote hain (average {a['avg_title_len']:.0f} akshar). "
            "Search me milne ke liye topic ke main shabd title me jodo."
            if hi else
            f"Titles are very short (avg {a['avg_title_len']:.0f} chars). "
            "Add the main topic keywords so search can find them."
        )
    # Number wale title: daava sirf tab jab channel ke apne data me dono
    # tarah ke title hon aur views ki tulna ho sake. Warna aam salah.
    num_med = a.get("numbered_median_views")
    unnum_med = a.get("unnumbered_median_views")
    enough = (a.get("n_numbered_with_views", 0) >= 3
              and a.get("n_unnumbered_with_views", 0) >= 3
              and num_med is not None and unnum_med)
    if enough and num_med > unnum_med * 1.2:
        out.append(
            f"Tumhare number wale title ke beech wale (median) views "
            f"({fmt(num_med)}) bina number wale ({fmt(unnum_med)}) se zyada "
            "hain — number wale title jaari rakho, har 3-4 video me ek aisa rakho."
            if hi else
            f"Your numbered titles' median views ({fmt(num_med)}) beat "
            f"unnumbered ones ({fmt(unnum_med)}) — keep using numbers, "
            "about one title in every 3-4."
        )
    elif a["n_titles"] >= 8 and a["with_number"] / n < 0.1:
        if enough:
            tips.append(
                f"Tumhare data me number wale title ka fayda abhi saaf nahi "
                f"dikha (median {fmt(num_med)} banaam {fmt(unnum_med)}), phir "
                "bhi aam taur par number wale title zyada click hote hain — "
                "ek-do baar aazma kar apna data dekho."
                if hi else
                f"Your own data does not clearly show a number-title benefit "
                f"yet (median {fmt(num_med)} vs {fmt(unnum_med)}); generally "
                "number titles get more clicks — test a couple and measure."
            )
        else:
            tips.append(
                f"{a['n_titles']} title me sirf {a['with_number']} me number hai. "
                "Tumhare channel par iska data abhi kam hai, par aam taur par "
                "number wale title (jaise '5 galtiyan') zyada click hote hain — "
                "har 3-4 video me ek aisa try karo."
                if hi else
                f"Only {a['with_number']} of {a['n_titles']} titles contain a "
                "number. Your channel does not have enough data to prove it "
                "here, but generally number titles get more clicks — try one "
                "every 3-4 videos."
            )
    if a["n_titles"] >= 8 and a["hindi_titles"] > 0 and a["mixed_titles"] == 0 and a["english_titles"] == 0:
        out.append(
            f"Saare {a['hindi_titles']} title sirf Hindi (Devanagari) me hain. "
            "Jo log English me search karte hain unhe video nahi milega — title ke ant me "
            "English me bhi wahi baat jodo, jaise '... | Hindi Bhajan Lyrics'."
            if hi else
            f"All {a['hindi_titles']} titles are Hindi-only. English searchers won't find them — "
            "append the English version of the topic to each title."
        )
    if a["repeated_words"] and a["repeated_words"][0][1] >= max(5, n * 0.5):
        w, c = a["repeated_words"][0]
        out.append(
            f"'{w}' shabd {a['n_titles']} me se {c} title me hai. Har title ek jaisa "
            "lagega to purane darshak click nahi karenge — har video ki khaas baat title me alag rakho."
            if hi else
            f"The word '{w}' appears in {c} of {a['n_titles']} titles. "
            "Vary titles so returning viewers see something new each time."
        )
    if a["caps_titles"] / n > 0.3:
        out.append(
            f"{a['caps_titles']} title poore bade aksharon (CAPS) me hain — ye chillane jaisa "
            "lagta hai aur click kam hota hai. Sirf 1-2 shabd bade rakho."
            if hi else
            f"{a['caps_titles']} titles are mostly ALL CAPS, which looks like shouting "
            "and hurts clicks. Capitalize only 1-2 words."
        )

    # Best day: sirf >=4 video wale din par, kamzor saboot label ke saath
    if a["best_day"] is not None:
        day = (DAYS_HI if hi else DAYS_EN)[a["best_day"]]
        out.append(
            f"{day} ko dale {a.get('best_day_videos', 0)} video ki views/day "
            f"({a.get('timezone', 'Asia/Kolkata')} samay se) sabse achhi rahi. "
            "Ye kamzor saboot hai, pakka niyam nahi — main video usi din "
            "daalkar khud aazmao."
            if hi else
            f"Your {a.get('best_day_videos', 0)} videos posted on {day} "
            f"({a.get('timezone', 'Asia/Kolkata')} time) had the best "
            "views/day. Weak evidence, not a proven rule — test it yourself."
        )
    elif a.get("best_day_note"):
        tips.append(
            "Best upload day: data abhi kam hai — kisi ek din 4 video hue "
            "hi nahi, isliye din ka daava nahi kiya gaya."
            if hi else
            "Best upload day: not enough data yet — no single day has 4 "
            "videos, so no day claim is made."
        )

    if not out and not tips:
        out.append(
            "Data me koi badi kamzori nahi dikhi — yahi gati aur format jaari rakho, "
            "aur har mahine ye report dobara chala kar badlaav dekho."
            if hi else
            "No major weakness in the data — keep this pace and format, "
            "and re-run this report monthly to track change."
        )
    lang_key = "hi" if hi else "en"
    return ([f"{DATA_LABEL[lang_key]} {x}" for x in out]
            + [f"{TIP_LABEL[lang_key]} {x}" for x in tips])


# --------------------------------------------------------------------------- #
# Report banana
# --------------------------------------------------------------------------- #

def verdict(a: dict, lang: str) -> str:
    s = a["scores"]["overall"]
    if s is None:
        return ("Data itna kam hai ki score banana sahi nahi hoga — "
                "pehle kuch video aur daalo." if lang == "hi" else
                "Too little data to score honestly — publish a few "
                "more videos first.")
    if lang == "hi":
        if s >= 80:
            return "Channel majboot haal me hai — ab scale karne ka samay hai."
        if s >= 65:
            return "Channel sahi disha me hai, kuch sudhaar se aur tez badhega."
        if s >= 50:
            return "Channel chal raha hai, par packaging aur niyamitata me sudhaar chahiye."
        if s >= 35:
            return "Channel abhi kamzor hai — neeche wale sudhaar pehle karo."
        return "Channel ko nayi shuruaat jaisi mehnat chahiye — niyamit upload se shuru karo."
    if s >= 80:
        return "The channel is in strong shape — time to scale."
    if s >= 65:
        return "The channel is heading the right way; a few fixes will speed it up."
    if s >= 50:
        return "The channel is running, but packaging and consistency need work."
    if s >= 35:
        return "The channel is weak right now — start with the fixes below."
    return "The channel needs a fresh-start effort — begin with regular uploads."


def build_rows(data: dict, a: dict, lang: str) -> list[tuple[str, str]]:
    hi = lang == "hi"
    days = DAYS_HI if hi else DAYS_EN
    rows = [
        ("Subscribers" if not hi else "Subscribers", fmt(a["subs"])),
        ("Jaache gaye video" if hi else "Videos analyzed", fmt(a["n_videos"])),
        ("Shorts / Lambe video" if hi else "Shorts / Long videos",
         f"{a['n_shorts']} / {a['n_longs']}"),
        ("Average views" if hi else "Average views", fmt(a["avg_views"])),
        ("Beech wale (median) views" if hi else "Median views", fmt(a["median_views"])),
        ("Sabse zyada views" if hi else "Highest views", fmt(a["max_views"])),
        ("Sabse kam views" if hi else "Lowest views", fmt(a["min_views"])),
        ("Shorts ke average views" if hi else "Shorts avg views", fmt(a["short_avg_views"])),
        ("Lambe video ke average views" if hi else "Long video avg views", fmt(a["long_avg_views"])),
        ("Average likes" if hi else "Average likes", fmt(a["avg_likes"])),
        ("Views per subscriber" if hi else "Views per subscriber",
         f"{a['views_per_sub']:.2f}" if a["views_per_sub"] is not None else "—"),
        ("Upload speed (video/hafte)" if hi else "Upload rate (videos/week)",
         f"{a['videos_per_week']:.1f}" if a["videos_per_week"] is not None else "—"),
        ("Aam gap (din)" if hi else "Average gap (days)",
         f"{a['avg_gap_days']:.1f}" if a["avg_gap_days"] is not None else "—"),
        ("Sabse lamba gap (din)" if hi else "Longest gap (days)",
         f"{a['max_gap_days']:.0f}" if a["max_gap_days"] is not None else "—"),
        ("Aakhri upload (din pehle)" if hi else "Last upload (days ago)",
         f"{a['last_upload_days']:.0f}" if a["last_upload_days"] is not None else "—"),
        ("Growth: taaza 10 vs pehle 10" if hi else "Growth: latest 10 vs previous 10",
         f"{a['growth_pct']:+.0f}%" if a["growth_pct"] is not None else "—"),
        ("Sabse achha din" if hi else "Best upload day",
         (f"{days[a['best_day']]} ({a.get('best_day_videos', 0)} video, "
          f"{a.get('timezone', 'Asia/Kolkata')})"
          if a["best_day"] is not None
          else ("data abhi kam hai" if hi else "not enough data yet"))),
        ("Title ki average lambai" if hi else "Avg title length",
         f"{a['avg_title_len']:.0f}" if a["avg_title_len"] is not None else "—"),
        ("Number wale title" if hi else "Titles with numbers",
         f"{a['with_number']}/{a['n_titles']}"),
        ("Sawaal (?) wale title" if hi else "Titles with questions",
         f"{a['with_question']}/{a['n_titles']}"),
        ("Hindi / English / Mixed title" if hi else "Hindi / English / Mixed titles",
         f"{a['hindi_titles']} / {a['english_titles']} / {a['mixed_titles']}"),
    ]
    return rows


def score_rows(a: dict, lang: str) -> list[tuple[str, int]]:
    hi = lang == "hi"
    s = a["scores"]
    return [
        ("Activity (kitna sakriya)" if hi else "Activity", s["activity"]),
        ("Consistency (niyamitata)" if hi else "Consistency", s["consistency"]),
        ("Packaging (title/thumbnail andaaz)" if hi else "Packaging", s["packaging"]),
        ("Performance (views/growth)" if hi else "Performance", s["performance"]),
    ]


def render_md(data: dict, a: dict, lang: str) -> str:
    hi = lang == "hi"
    name = data.get("name") or data["url"]
    s = a["scores"]
    lines = [
        f"# {'Channel Report' if not hi else 'Channel ki Report'} — {name}",
        "",
        f"- Channel: {data['url']}",
        f"- {'Report ki tareekh' if hi else 'Report date'}: {datetime.now().strftime('%d %B %Y')}",
        f"- **{'Kul score' if hi else 'Overall score'}: "
        f"{s['overall'] if s['overall'] is not None else '—'}/100 (Grade {s['grade']})**",
        f"- {verdict(a, lang)}",
        "",
        f"## {'Score ka hisaab' if hi else 'Score breakdown'}",
        "",
    ]
    for label, val in score_rows(a, lang):
        if val is None:
            lines.append(f"- {label}: **—** (data kam hai / not enough data)")
        else:
            bar = "█" * (val // 5) + "░" * (20 - val // 5)
            lines.append(f"- {label}: **{val}/100** `{bar}`")
    if a.get("missing_components"):
        lines.append("")
        lines.append(
            "- Note: " + ", ".join(a["missing_components"]) +
            " ka data nahi mila, isliye overall score baaki hisson ke "
            "weights ko renormalize karke bana hai." if hi else
            "- Note: no data for " + ", ".join(a["missing_components"]) +
            "; overall renormalizes the weights of available components.")
    lines += ["", f"## {'Aankde' if hi else 'Numbers'}", "", "| | |", "|---|---|"]
    for k, v in build_rows(data, a, lang):
        lines.append(f"| {k} | {v} |")

    if a["top_video"]:
        tv = a["top_video"]
        lines += [
            "",
            f"## {'Sabse zyada chala video' if hi else 'Best video'}",
            "",
            f"- **{tv['title']}** — {fmt(tv.get('view_count'))} views",
            f"- https://www.youtube.com/watch?v={tv['id']}",
        ]
    if a["bottom_video"] and a["bottom_video"] is not a["top_video"]:
        bv = a["bottom_video"]
        lines += [
            "",
            f"## {'Sabse kam chala video' if hi else 'Weakest video'}",
            "",
            f"- **{bv['title']}** — {fmt(bv.get('view_count'))} views",
            f"- https://www.youtube.com/watch?v={bv['id']}",
        ]
    if a["repeated_words"]:
        words = ", ".join(f"{w} ({c})" for w, c in a["repeated_words"][:6])
        lines += ["", f"## {'Title me dohraaye shabd' if hi else 'Repeated title words'}", "", words]

    lines += ["", f"## {'Kya sudharna hai' if hi else 'What to improve'}", ""]
    for i, sug in enumerate(suggestions(a, lang), 1):
        lines.append(f"{i}. {sug}")
    lines += [
        "",
        "---",
        ("*Ye report public data se bani hai (yt-dlp). Andar ke analytics "
         "(CTR, watch time) isme nahi hote.*" if hi else
         "*Built from public data via yt-dlp. Private analytics "
         "(CTR, watch time) are not included.*"),
        "",
    ]
    return "\n".join(lines)


def render_html(data: dict, a: dict, lang: str) -> str:
    hi = lang == "hi"
    name = html.escape(data.get("name") or data["url"])
    s = a["scores"]
    esc = html.escape

    score_html = ""
    for label, val in score_rows(a, lang):
        if val is None:
            score_html += f"""
        <div class="score">
          <div class="score-head"><span>{esc(label)}</span><b>—</b></div>
          <div class="muted">{'data kam hai' if hi else 'not enough data'}</div>
        </div>"""
            continue
        color = "#2e9e4f" if val >= 65 else "#e0a100" if val >= 45 else "#d64545"
        score_html += f"""
        <div class="score">
          <div class="score-head"><span>{esc(label)}</span><b>{val}/100</b></div>
          <div class="bar"><div class="fill" style="width:{val}%;background:{color}"></div></div>
        </div>"""

    rows_html = "".join(
        f"<tr><td>{esc(k)}</td><td class='num'>{esc(v)}</td></tr>"
        for k, v in build_rows(data, a, lang)
    )
    sug_html = "".join(f"<li>{esc(x)}</li>" for x in suggestions(a, lang))

    top_html = ""
    if a["top_video"]:
        tv = a["top_video"]
        top_html = f"""
        <h2>{'Sabse zyada chala video' if hi else 'Best video'}</h2>
        <p><a href="https://www.youtube.com/watch?v={esc(tv['id'])}">{esc(tv['title'])}</a>
        — {fmt(tv.get('view_count'))} views</p>"""

    return f"""<!DOCTYPE html>
<html lang="{'hi' if hi else 'en'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} — Channel Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
         margin: 0; padding: 16px; background: #f6f7f9; color: #1c1e21; }}
  .card {{ max-width: 720px; margin: 0 auto; background: #fff; border-radius: 14px;
           padding: 20px; box-shadow: 0 2px 10px rgba(0,0,0,.08); }}
  h1 {{ font-size: 1.4rem; margin: 0 0 4px; }}
  h2 {{ font-size: 1.1rem; margin: 22px 0 8px; }}
  .muted {{ color: #666; font-size: .9rem; }}
  .big {{ font-size: 2.6rem; font-weight: 800; margin: 10px 0 0; }}
  .grade {{ display: inline-block; background: #1c1e21; color: #fff; border-radius: 8px;
            padding: 2px 10px; font-weight: 700; vertical-align: middle; }}
  .score {{ margin: 10px 0; }}
  .score-head {{ display: flex; justify-content: space-between; font-size: .95rem; }}
  .bar {{ height: 10px; background: #e8eaed; border-radius: 6px; overflow: hidden; }}
  .fill {{ height: 100%; border-radius: 6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: .95rem; }}
  td {{ padding: 7px 4px; border-bottom: 1px solid #eee; }}
  td.num {{ text-align: right; font-weight: 600; white-space: nowrap; }}
  ol {{ padding-left: 20px; }} li {{ margin: 8px 0; line-height: 1.5; }}
  a {{ color: #0b57d0; text-decoration: none; word-break: break-word; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #141518; color: #e8eaed; }}
    .card {{ background: #1f2124; box-shadow: none; }}
    td {{ border-bottom-color: #333; }} .bar {{ background: #333; }}
    .muted {{ color: #9aa0a6; }} a {{ color: #8ab4f8; }}
  }}
</style>
</head>
<body>
<div class="card">
  <h1>{name}</h1>
  <div class="muted"><a href="{esc(data['url'])}">{esc(data['url'])}</a> ·
    {datetime.now().strftime('%d %B %Y')}</div>
  <div class="big">{s['overall'] if s['overall'] is not None else '—'}<span style="font-size:1.2rem;color:#888">/100</span>
    <span class="grade">{s['grade']}</span></div>
  <p>{esc(verdict(a, lang))}</p>
  <h2>{'Score ka hisaab' if hi else 'Score breakdown'}</h2>
  {score_html}
  <h2>{'Aankde' if hi else 'Numbers'}</h2>
  <table>{rows_html}</table>
  {top_html}
  <h2>{'Kya sudharna hai' if hi else 'What to improve'}</h2>
  <ol>{sug_html}</ol>
  <p class="muted">{'Ye report public data se bani hai. Andar ke analytics (CTR, watch time) isme nahi hote.'
    if hi else 'Built from public data. Private analytics (CTR, watch time) are not included.'}</p>
</div>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="YouTube channel ka public-data analysis — bina API key ke."
    )
    p.add_argument("channel", help="Channel handle (@Naam), URL, ya channel ID")
    p.add_argument("--videos", type=int, default=30,
                   help="Kitne taaza video jaanchne hain (default 30)")
    p.add_argument("--lang", choices=["hi", "en"], default="hi",
                   help="Report ki bhasha: hi (default) ya en")
    p.add_argument("--out", default=".",
                   help="Report kahan rakhein (default: yahi folder)")
    p.add_argument("--tz", default="Asia/Kolkata",
                   help="Best day/time ke liye timezone (default Asia/Kolkata; "
                        "UTC, America/New_York, +05:30 bhi chalega)")
    p.add_argument("--no-enrich", action="store_true",
                   help="Sirf flat data use karo (tez, par timestamp/likes nahi milenge)")
    args = p.parse_args(argv)

    url = normalize_channel_url(args.channel)
    print(f"Channel ka data la raha hoon: {url} ...")
    data = fetch_channel(url, limit=max(1, args.videos), enrich=not args.no_enrich)

    for err in data.get("fetch_errors") or []:
        print(f"Chetaavni: kuch data nahi aaya — {err}")
    if data.get("enrich_error_count"):
        print(f"Chetaavni: {data['enrich_error_count']} video ki detail nahi "
              f"aayi (pehli wajah: {data.get('enrich_error_sample')})")
    if not data["videos"]:
        print("Koi video nahi mila. Handle/URL jaancho, ya channel par video hai ya nahi dekho.")
        return 1
    if not data.get("name"):
        data["name"] = args.channel

    a = analyze(data, tz=args.tz)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "report.md"
    html_path = out_dir / "report.html"
    md_path.write_text(render_md(data, a, args.lang), encoding="utf-8")
    html_path.write_text(render_html(data, a, args.lang), encoding="utf-8")

    s = a["scores"]
    print()
    print(f"=== {data['name']} ===")
    print(f"Subscribers : {fmt(a['subs'])}")
    print(f"Video jaache: {a['n_videos']}  (Shorts {a['n_shorts']} / Lambe {a['n_longs']})")
    print(f"Average views: {fmt(a['avg_views'])}   Median: {fmt(a['median_views'])}")
    def _sc(v):
        return "—" if v is None else str(v)
    print(f"Score       : {_sc(s['overall'])}/100 (Grade {s['grade']})")
    print(f"  Activity {_sc(s['activity'])} | Consistency {_sc(s['consistency'])} | "
          f"Packaging {_sc(s['packaging'])} | Performance {_sc(s['performance'])}")
    if a.get("missing_components"):
        print("  Note: " + ", ".join(a["missing_components"]) +
              " ka data nahi mila; overall baaki hisson se renormalize hua.")
    print()
    print("Pehle 3 sudhaar:")
    for i, sug in enumerate(suggestions(a, args.lang)[:3], 1):
        print(f"  {i}. {sug}")
    print()
    print(f"Poori report: {md_path}  aur  {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
