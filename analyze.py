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
import html
import math
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    sys.exit("yt-dlp nahi mila. Pehle chalao:  pip install -r requirements.txt")


# --------------------------------------------------------------------------- #
# Chhote helpers
# --------------------------------------------------------------------------- #

def fmt(n) -> str:
    """1234567 -> 12,34,567 (Indian style) ; None -> '—'"""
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
        return f"{int(n):,}"
    return f"{n:,.1f}"


def safe_mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def safe_median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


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


def fetch_tab(channel_url: str, tab: str, limit: int) -> list[dict]:
    """Channel ke ek tab (/videos ya /shorts) ki flat list."""
    url = f"{channel_url}/{tab}"
    try:
        with _ydl(flat=True) as ydl:
            ydl.params["playlistend"] = limit
            info = ydl.extract_info(url, download=False)
    except Exception:
        return []
    if not info:
        return []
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
                "is_short_tab": tab == "shorts",
                "timestamp": e.get("timestamp"),
                "like_count": e.get("like_count"),
            }
        )
    return entries


def enrich_one(video_id: str) -> dict:
    """Ek video ki poori public jaankari (timestamp, likes, subscribers)."""
    try:
        with _ydl(flat=False) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False
            )
    except Exception:
        return {}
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
    # Pehle dono tab ki flat list (tez hai)
    long_videos = fetch_tab(channel_url, "videos", limit)
    shorts = fetch_tab(channel_url, "shorts", limit)

    # Agar dono khaali hain to seedha channel page try karo
    if not long_videos and not shorts:
        long_videos = fetch_tab(channel_url, "", limit) if False else []
        try:
            with _ydl(flat=True) as ydl:
                ydl.params["playlistend"] = limit
                info = ydl.extract_info(channel_url, download=False)
            for e in (info or {}).get("entries") or []:
                # entries tab-playlists bhi ho sakti hain; sirf video id wale lo
                if e and e.get("id") and len(str(e["id"])) == 11:
                    long_videos.append(
                        {
                            "id": e["id"],
                            "title": e.get("title") or "",
                            "view_count": e.get("view_count"),
                            "duration": e.get("duration"),
                            "is_short_tab": False,
                            "timestamp": None,
                            "like_count": None,
                        }
                    )
        except Exception:
            pass

    # Merge + dedupe (Shorts tab wali pehchan jeetegi)
    by_id: dict[str, dict] = {}
    for v in long_videos + shorts:
        if v["id"] in by_id:
            by_id[v["id"]]["is_short_tab"] = by_id[v["id"]]["is_short_tab"] or v["is_short_tab"]
        else:
            by_id[v["id"]] = dict(v)
    videos = list(by_id.values())

    channel_name = None
    subscribers = None

    if enrich and videos:
        # Dono tab ke video ki detail parallel me lao (timestamp/likes/subs
        # ke liye), phir timestamp se taaza `limit` chune jayenge
        targets = videos[: max(limit * 2, limit)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            details = list(pool.map(lambda v: enrich_one(v["id"]), targets))
        for v, d in zip(targets, details):
            if not d:
                continue
            for key in ("timestamp", "like_count", "view_count", "duration"):
                if d.get(key) is not None:
                    v[key] = d[key]
            v["tags"] = d.get("tags") or []
            if d.get("channel"):
                channel_name = d["channel"]
            if d.get("channel_follower_count") is not None:
                subscribers = d["channel_follower_count"]

    # Short pehchan: Shorts tab me hai, ya duration <= 60 sec
    for v in videos:
        v["is_short"] = bool(v.get("is_short_tab")) or (
            v.get("duration") is not None and v["duration"] <= 60
        )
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


def analyze(data: dict) -> dict:
    videos = data["videos"]
    subs = data.get("subscribers")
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

    # Best day / time (UTC se local-ish andaz; sirf pattern ke liye)
    day_counter: Counter = Counter()
    hour_counter: Counter = Counter()
    day_views: dict[int, list] = {}
    for v in videos:
        if v.get("timestamp"):
            dt = datetime.fromtimestamp(v["timestamp"], tz=timezone.utc)
            day_counter[dt.weekday()] += 1
            hour_counter[dt.hour] += 1
            if v.get("view_count") is not None:
                day_views.setdefault(dt.weekday(), []).append(v["view_count"])
    best_day = None
    if day_views:
        best_day = max(day_views, key=lambda d: safe_mean(day_views[d]) or 0)

    # Growth: taaza 10 vs usse pehle ke 10 (timestamp order me)
    dated = [v for v in videos if v.get("timestamp") and v.get("view_count") is not None]
    recent10 = [v["view_count"] for v in dated[:10]]
    prev10 = [v["view_count"] for v in dated[10:20]]
    growth_pct = None
    if recent10 and prev10 and safe_mean(prev10):
        growth_pct = (safe_mean(recent10) - safe_mean(prev10)) / safe_mean(prev10) * 100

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

    top_video = max(videos, key=lambda v: v.get("view_count") or -1, default=None)
    bottom_video = min(
        [v for v in videos if v.get("view_count") is not None],
        key=lambda v: v["view_count"], default=None,
    )

    # ---- Scores (0-100) -------------------------------------------------- #
    # Activity: kitna taaza + kitni baar upload
    activity = 50.0
    if last_upload_days is not None:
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

    # Consistency: gaps kitne barabar hain
    consistency = 50.0
    if len(gaps_days) >= 3 and safe_mean(gaps_days):
        # Sabse lamba gap sabse bada sanket hai; ek hi din kai upload
        # (burst) ko sazaa nahi milni chahiye
        max_gap = max(gaps_days)
        if max_gap <= 2:
            consistency = 95.0
        elif max_gap <= 7:
            consistency = 80.0
        elif max_gap <= 14:
            consistency = 62.0
        elif max_gap <= 30:
            consistency = 42.0
        elif max_gap <= 90:
            consistency = 25.0
        else:
            consistency = 10.0
        cv = statistics.pstdev(gaps_days) / safe_mean(gaps_days)
        consistency = clamp(consistency - min(cv * 8, 15))
    elif gaps_days:
        consistency = 60.0

    # Packaging: title ki lambai, number/sawaal, dohraav
    packaging = 50.0
    if title_lens:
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

    # Performance: views vs subscribers + growth
    performance = 50.0
    avg_views = safe_mean(views)
    views_per_sub = (avg_views / subs) if (avg_views is not None and subs) else None
    if views_per_sub is not None:
        bonus_scale = 0.5 if (subs or 0) < 100 else 1.0
        if views_per_sub >= 1:
            performance += 35 * bonus_scale
        elif views_per_sub >= 0.3:
            performance += 25 * bonus_scale
        elif views_per_sub >= 0.1:
            performance += 12 * bonus_scale
        elif views_per_sub < 0.02:
            performance -= 15
    if growth_pct is not None:
        if growth_pct >= 50:
            performance += 15
        elif growth_pct >= 10:
            performance += 8
        elif growth_pct <= -50:
            performance -= 15
        elif growth_pct <= -10:
            performance -= 8
    performance = clamp(performance)

    overall = round(
        activity * 0.25 + consistency * 0.20 + packaging * 0.25 + performance * 0.30
    )
    grade = (
        "A+" if overall >= 90 else "A" if overall >= 80 else
        "B" if overall >= 65 else "C" if overall >= 50 else
        "D" if overall >= 35 else "E"
    )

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
        "day_counter": day_counter,
        "hour_counter": hour_counter,
        "growth_pct": growth_pct,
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
            "activity": round(activity),
            "consistency": round(consistency),
            "packaging": round(packaging),
            "performance": round(performance),
            "overall": overall,
            "grade": grade,
        },
    }


# --------------------------------------------------------------------------- #
# Suggestions — har salah ke peeche ek measured number
# --------------------------------------------------------------------------- #

DAYS_HI = ["Somvaar", "Mangalvaar", "Budhvaar", "Guruvaar", "Shukravaar", "Shanivaar", "Ravivaar"]
DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def suggestions(a: dict, lang: str) -> list[str]:
    hi = lang == "hi"
    out: list[str] = []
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
    if a["views_per_sub"] is not None and a["views_per_sub"] >= 1:
        out.append(
            f"Average views ({fmt(a['avg_views'])}) subscribers ({fmt(a['subs'])}) se zyada hain — "
            "ye achha signal hai, video naye logo tak ja raha hai. Jo topic sabse zyada chala, "
            "usi par series banao."
            if hi else
            f"Average views ({fmt(a['avg_views'])}) exceed subscribers ({fmt(a['subs'])}) — "
            "videos reach new viewers. Build a series around the best topic."
        )

    # Growth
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
    if a["n_titles"] >= 8 and a["with_number"] / n < 0.1:
        out.append(
            f"{a['n_titles']} title me sirf {a['with_number']} me number hai. "
            "Number wale title (jaise '5 galtiyan', '7 din me') zyada click hote hain — "
            "har 3-4 video me ek aisa try karo."
            if hi else
            f"Only {a['with_number']} of {a['n_titles']} titles contain a number. "
            "Number titles get more clicks — try one every 3-4 videos."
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

    # Best day
    if a["best_day"] is not None and a["n_videos"] >= 10:
        day = (DAYS_HI if hi else DAYS_EN)[a["best_day"]]
        out.append(
            f"Data ke hisaab se {day} ko dale gaye video sabse zyada chale hain. "
            f"Main video {day} ko dalne ki aadat banao."
            if hi else
            f"Videos posted on {day} performed best in this data. "
            f"Make {day} your main upload day."
        )

    if not out:
        out.append(
            "Data me koi badi kamzori nahi dikhi — yahi gati aur format jaari rakho, "
            "aur har mahine ye report dobara chala kar badlaav dekho."
            if hi else
            "No major weakness in the data — keep this pace and format, "
            "and re-run this report monthly to track change."
        )
    return out


# --------------------------------------------------------------------------- #
# Report banana
# --------------------------------------------------------------------------- #

def verdict(a: dict, lang: str) -> str:
    s = a["scores"]["overall"]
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
         days[a["best_day"]] if a["best_day"] is not None else "—"),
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
        f"- **{'Kul score' if hi else 'Overall score'}: {s['overall']}/100 (Grade {s['grade']})**",
        f"- {verdict(a, lang)}",
        "",
        f"## {'Score ka hisaab' if hi else 'Score breakdown'}",
        "",
    ]
    for label, val in score_rows(a, lang):
        bar = "█" * (val // 5) + "░" * (20 - val // 5)
        lines.append(f"- {label}: **{val}/100** `{bar}`")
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
  <div class="big">{s['overall']}<span style="font-size:1.2rem;color:#888">/100</span>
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
    p.add_argument("--no-enrich", action="store_true",
                   help="Sirf flat data use karo (tez, par timestamp/likes nahi milenge)")
    args = p.parse_args(argv)

    url = normalize_channel_url(args.channel)
    print(f"Channel ka data la raha hoon: {url} ...")
    data = fetch_channel(url, limit=max(1, args.videos), enrich=not args.no_enrich)

    if not data["videos"]:
        print("Koi video nahi mila. Handle/URL jaancho, ya channel par video hai ya nahi dekho.")
        return 1
    if not data.get("name"):
        data["name"] = args.channel

    a = analyze(data)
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
    print(f"Score       : {s['overall']}/100 (Grade {s['grade']})")
    print(f"  Activity {s['activity']} | Consistency {s['consistency']} | "
          f"Packaging {s['packaging']} | Performance {s['performance']}")
    print()
    print("Pehle 3 sudhaar:")
    for i, sug in enumerate(suggestions(a, args.lang)[:3], 1):
        print(f"  {i}. {sug}")
    print()
    print(f"Poori report: {md_path}  aur  {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
