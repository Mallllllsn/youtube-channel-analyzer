"""Public audit engine — wraps the repo's analyze.py (Toro engine).

Fixes vs v1: age-normalized growth (views/day), upload-day claim only
with enough samples and labelled weak evidence, score transparency
(formula + evidence per component).
"""
from __future__ import annotations

import statistics
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analyze as core  # noqa: E402  (repo-root CLI module, reused)

from .doctor import doctor_public  # noqa: E402
from .i18n import t  # noqa: E402
from .titles import analyze_titles, check_thumbnail  # noqa: E402

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _views_per_day(videos, now):
    out = []
    for v in videos:
        if v.get("timestamp") and v.get("view_count") is not None:
            age_days = max((now - v["timestamp"]) / 86400, 0.5)
            out.append(v["view_count"] / age_days)
    return out


def score_transparency(a: dict) -> list[dict]:
    s = a["scores"]
    return [
        {"component": "activity", "score": s["activity"], "weight": 0.25,
         "formula": "50 base; +30 if last upload <=2d (+20 <=7d, +5 <=30d, -20 <=90d, -40 older); +20 if >=7 videos/week (+15 >=3, +8 >=1, -15 <0.25)",
         "evidence": {"last_upload_days": _r(a.get("last_upload_days")),
                      "videos_per_week": _r(a.get("videos_per_week"))}},
        {"component": "consistency", "score": s["consistency"], "weight": 0.20,
         "formula": "smooth piecewise-linear on longest recent gap (0d:98, 2d:95, 7d:80, 14d:62, 30d:42, 90d:25, 180d:10; no cliffs) minus variation penalty min(cv*8,15); null if <3 gaps",
         "evidence": {"max_gap_days": _r(a.get("max_gap_days")),
                      "avg_gap_days": _r(a.get("avg_gap_days"))}},
        {"component": "packaging", "score": s["packaging"], "weight": 0.25,
         "formula": "50 base; +20 avg title 30-70 chars; +8 if >=20% titles have a number; +7 if >=10% have a question; -10 if >30% CAPS; -12 one word in >=50% titles; -5 Hindi-only titles",
         "evidence": {"avg_title_len": _r(a.get("avg_title_len")),
                      "titles_with_number": a.get("with_number"),
                      "titles_with_question": a.get("with_question"),
                      "caps_titles": a.get("caps_titles"),
                      "repeated_words": a.get("repeated_words")}},
        {"component": "performance", "score": s["performance"], "weight": 0.30,
         "formula": "50 base; views/subscriber bands (+35 >=1, +25 >=0.3, +12 >=0.1, -15 <0.02; halved under 100 subs); growth bands (+15 >=50%, +8 >=10%, -8 <=-10%, -15 <=-50%)",
         "evidence": {"avg_views": _r(a.get("avg_views")),
                      "subscribers": a.get("subs"),
                      "views_per_sub": _r(a.get("views_per_sub")),
                      "growth_median_views_day_pct": _r(a.get("growth_views_per_day_pct"))}},
        {"component": "overall", "score": s["overall"], "weight": 1.0,
         "formula": "0.25*activity + 0.20*consistency + 0.25*packaging + 0.30*performance; missing components are null (not 50) and weights renormalize over available ones",
         "evidence": {"grade": s["grade"],
                      "missing_components": a.get("missing_components", [])}},
    ]


def _r(x, nd=2):
    return round(x, nd) if isinstance(x, (int, float)) else x


def public_audit(channel: str, lang: str = "hi", limit: int = 30,
                 thumbnails: int = 3, tz: str = "Asia/Kolkata") -> dict:
    url = core.normalize_channel_url(channel)
    data = core.fetch_channel(url, limit)
    if not data["videos"]:
        reasons = "; ".join(data.get("fetch_errors") or [])
        raise ValueError(
            f"No public videos found for {channel!r}. Check the handle/URL."
            + (f" Fetch problem: {reasons}" if reasons else ""))
    a = core.analyze(data, tz=tz)
    videos = data["videos"]

    # Growth: median views/day (age-normalized), recent 10 vs previous 10.
    growth_vpd = a.get("growth_views_per_day_pct")
    if growth_vpd is not None:
        growth_vpd = round(growth_vpd, 1)

    # Best upload day: core computes it in the chosen timezone (default
    # IST), median views/day, only with >=4 videos that day.
    best_day = None
    if a.get("best_day") is not None:
        best_day = {"day": DAYS[a["best_day"]],
                    "videos_that_day": a.get("best_day_videos"),
                    "timezone": tz,
                    "evidence_strength": "weak",
                    "note": t("weak_evidence", lang)}

    titles = analyze_titles([v["title"] for v in videos])
    thumb_checks = [check_thumbnail(v["id"]) for v in
                    sorted(videos, key=lambda v: v.get("view_count") or 0,
                           reverse=True)[:thumbnails]]
    clean_a = {k: (_r(v) if isinstance(v, float) else v)
               for k, v in a.items()
               if k not in ("day_counter", "hour_counter", "top_video",
                            "bottom_video", "best_day")}
    def brief(v):
        if not v:
            return None
        return {"id": v["id"], "title": v["title"],
                "views": v.get("view_count"), "is_short": v.get("is_short"),
                "url": f"https://www.youtube.com/watch?v={v['id']}"}
    return {
        "kind": "public_audit",
        "channel_input": channel,
        "channel_url": url,
        "channel_name": data.get("name"),
        "subscribers": data.get("subscribers"),
        "lang": lang,
        "videos_analyzed": len(videos),
        "analysis": clean_a,
        "top_video": brief(a.get("top_video")),
        "bottom_video": brief(a.get("bottom_video")),
        "growth_views_per_day_pct": growth_vpd,
        "best_upload_day": best_day,
        "best_upload_day_note": (None if best_day
                                 else t("not_enough_data", lang)),
        "timezone": tz,
        "fetch_warnings": (data.get("fetch_errors") or [])
        + ([f"{data['enrich_error_count']} video details could not be "
            f"loaded ({data.get('enrich_error_sample')})"]
           if data.get("enrich_error_count") else []),
        "score_transparency": score_transparency(a),
        "score_note": t("score_note", lang),
        "title_analysis": {k: titles[k] for k in
                           ("count", "avg_score", "best", "worst")},
        "thumbnail_checks": thumb_checks,
        "doctor": doctor_public(a, lang),
        "videos": [brief(v) | {"timestamp": v.get("timestamp")} for v in videos],
        "disclaimer": ("Public-data estimate via yt-dlp; CTR/retention are "
                       "not public — use CSV audit for those."),
    }


def competitor_audit(channels: list[str], lang: str = "hi",
                     limit: int = 20, tz: str = "Asia/Kolkata") -> dict:
    if not (2 <= len(channels) <= 3):
        raise ValueError("Give 2 or 3 channels to compare.")
    results = []
    for ch in channels:
        r = public_audit(ch, lang=lang, limit=limit, thumbnails=0, tz=tz)
        a = r["analysis"]
        results.append({
            "channel": r["channel_name"] or ch, "url": r["channel_url"],
            "subscribers": r["subscribers"],
            "overall_score": a["scores"]["overall"], "grade": a["scores"]["grade"],
            "avg_views": a.get("avg_views"), "median_views": a.get("median_views"),
            "short_avg_views": a.get("short_avg_views"),
            "long_avg_views": a.get("long_avg_views"),
            "videos_per_week": a.get("videos_per_week"),
            "growth_views_per_day_pct": r["growth_views_per_day_pct"],
            "title_avg_score": r["title_analysis"]["avg_score"],
        })
    winner = max(results, key=lambda x: x["overall_score"] or -1)
    return {"kind": "competitor", "lang": lang, "channels": results,
            "highest_score": winner["channel"],
            "note": "Scores use the same published rules for every channel; "
                    "compare patterns, not just totals."}
