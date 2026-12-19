"""YouTube Studio CSV audit — creator's own export only.

Adapted from CreatorLens csv_analyzer, with fixes:
- Studio "Total"/summary rows are excluded (no double counting).
- Hindi Studio column headers are supported.
- stdlib csv instead of pandas; missing metrics stay missing, never zero.
"""
from __future__ import annotations

import csv
import io
import re
import statistics
from datetime import datetime
from typing import Any

ALIASES: dict[str, set[str]] = {
    "title": {"video", "videotitle", "content", "title",
              "वीडियो", "वीडियोशीर्षक", "शीर्षक", "सामग्री"},
    "publish_date": {"videopublishtime", "publishdate", "publishedat",
                     "datepublished", "वीडियोप्रकाशनसमय", "प्रकाशनतिथि"},
    "views": {"views", "videoviews", "व्यूज़", "व्यूज", "देखनेकीसंख्या"},
    "watch_time_hours": {"watchtimehours", "watchtimehrs",
                         "वॉचटाइमघंटे", "देखनेका समयघंटे"},
    "impressions": {"impressions", "इंप्रेशन", "इम्प्रेशन"},
    "ctr": {"impressionsclickthroughrate", "impressionsclickthroughratepercent",
            "ctr", "इंप्रेशनक्लिकथ्रूरेट", "क्लिकथ्रूरेट"},
    "avg_view_duration": {"averageviewduration", "avgviewduration",
                          "औसतव्यूअवधि", "औसतदेखनेकीअवधि"},
    "avg_percentage_viewed": {"averagepercentageviewed", "avgpercentageviewed",
                              "averageviewedpercentage",
                              "औसतप्रतिशतदेखागया", "औसतदेखागयाप्रतिशत"},
    "likes": {"likes", "पसंद", "लाइक"},
    "comments": {"comments", "टिप्पणियाँ", "टिप्पणियां", "कमेंट"},
    "shares": {"shares", "शेयर"},
    "subscribers_gained": {"subscribersgained", "प्राप्तसब्सक्राइबर",
                           "नएसब्सक्राइबर"},
    "video_duration": {"videoduration", "duration", "वीडियोअवधि", "अवधि"},
}
NUMERIC = ("views", "watch_time_hours", "impressions", "ctr",
           "avg_percentage_viewed", "likes", "comments", "shares",
           "subscribers_gained")
TOTAL_WORDS = {"total", "कुल", "कुलयोग", "योग", "grandtotal", "summary"}


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097F]+", "",
                  str(value).strip().lower().replace("\ufeff", ""))


def _find_columns(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for canonical, aliases in ALIASES.items():
        for column in columns:
            if _key(column) in aliases:
                mapping[canonical] = column
                break
    return mapping


def _number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("\u00a0", "")
    if not text or text in {"—", "-", "n/a", "N/A"}:
        return None
    text = text.replace("%", "").replace("₹", "").replace("$", "")
    try:
        return float(text)
    except ValueError:
        return None


def _duration_seconds(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) in (2, 3):
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            return None
        return float(nums[0] * 60 + nums[1]) if len(nums) == 2 else \
            float(nums[0] * 3600 + nums[1] * 60 + nums[2])
    return _number(text)


def _is_total_row(row: dict, mapping: dict[str, str]) -> bool:
    title_col = mapping.get("title")
    if title_col:
        if _key(row.get(title_col, "")) in TOTAL_WORDS:
            return True
    # First cell often holds "Total" even without a title column match.
    first = next(iter(row.values()), "")
    return _key(first) in TOTAL_WORDS


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 2) if xs else None


def analyze_csv_bytes(raw: bytes, filename: str = "upload.csv",
                      lang: str = "en") -> dict[str, Any]:
    if not raw:
        raise ValueError("The uploaded CSV is empty.")
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("Could not read CSV headers.")
    mapping = _find_columns([str(c) for c in reader.fieldnames])
    if "views" not in mapping and not ({"title", "publish_date"} & set(mapping)):
        raise ValueError(
            "This does not look like a video-level YouTube Studio report. "
            "Export a content report with Views / Video title "
            "(Hindi headers are also supported).")

    rows: list[dict[str, Any]] = []
    total_rows_excluded = 0
    for raw_row in reader:
        if not any(str(v).strip() for v in raw_row.values() if v is not None):
            continue
        if _is_total_row(raw_row, mapping):
            total_rows_excluded += 1
            continue
        row: dict[str, Any] = {}
        for canonical, source in mapping.items():
            value = raw_row.get(source)
            if canonical in NUMERIC:
                row[canonical] = _number(value)
            elif canonical in ("avg_view_duration", "video_duration"):
                row[canonical] = _duration_seconds(value)
            elif canonical == "publish_date":
                row[canonical] = _parse_date(value)
            else:
                row[canonical] = str(value).strip() if value else ""
        rows.append(row)
    if not rows:
        raise ValueError("The CSV has headers but no video rows.")

    def col(name):
        return [r[name] for r in rows if r.get(name) is not None]

    views, impressions = col("views"), col("impressions")
    # Weighted CTR only from rows having both CTR and impressions.
    pairs = [(r["ctr"], r["impressions"]) for r in rows
             if r.get("ctr") is not None and r.get("impressions")]
    weighted_ctr = (round(sum(c * i for c, i in pairs) / sum(i for _, i in pairs), 2)
                    if pairs else _mean(col("ctr")))

    dates = sorted(d for d in col("publish_date") if d)
    cadence = None
    if len(dates) >= 2:
        gaps = [(b - a).total_seconds() / 86400 for a, b in zip(dates, dates[1:])]
        cadence = round(statistics.median(gaps), 2)

    ranked = sorted([r for r in rows if r.get("title") and r.get("views") is not None],
                    key=lambda r: r["views"], reverse=True)
    def brief(r):
        return {"title": r["title"], "views": int(r["views"]),
                "ctr": r.get("ctr"),
                "avg_percentage_viewed": r.get("avg_percentage_viewed")}
    metrics = {
        "video_rows": len(rows),
        "total_rows_excluded": total_rows_excluded,
        "total_views_in_export": int(sum(views)) if views else None,
        "median_views": round(statistics.median(views), 2) if views else None,
        "mean_views": _mean(views),
        "total_watch_time_hours": (round(sum(col("watch_time_hours")), 2)
                                   if col("watch_time_hours") else None),
        "total_impressions": int(sum(impressions)) if impressions else None,
        "weighted_ctr_percent": weighted_ctr,
        "mean_avg_view_duration_seconds": _mean(col("avg_view_duration")),
        "mean_avg_percentage_viewed": _mean(col("avg_percentage_viewed")),
        "total_subscribers_gained": (int(sum(col("subscribers_gained")))
                                     if col("subscribers_gained") else None),
        "total_likes": int(sum(col("likes"))) if col("likes") else None,
        "total_comments": int(sum(col("comments"))) if col("comments") else None,
        "total_shares": int(sum(col("shares"))) if col("shares") else None,
        "median_days_between_uploads": cadence,
    }
    expected = ["title", "publish_date", "views", "watch_time_hours",
                "impressions", "ctr", "avg_view_duration",
                "avg_percentage_viewed", "likes", "comments", "shares",
                "subscribers_gained"]
    present = sorted(mapping.keys())
    return {
        "kind": "csv_audit",
        "filename": filename,
        "lang": lang,
        "confidence": ("high" if len(rows) >= 20 and len(present) >= 6
                       else "medium" if len(rows) >= 8 and len(present) >= 4
                       else "low"),
        "metrics": metrics,
        "coverage": {"detected_columns": present,
                     "missing_recommended_columns":
                         [x for x in expected if x not in mapping]},
        "top_videos": [brief(r) for r in ranked[:5]],
        "lowest_videos": [brief(r) for r in ranked[-5:]] if len(ranked) > 5 else [],
        "recommendations": _recommendations(rows, metrics, mapping),
        "disclaimer": ("Analysis of the file you uploaded — not official "
                       "YouTube metrics and no promise of future performance. "
                       "Comparisons are within this export only."),
    }


def _parse_date(value):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d/%m/%Y",
                "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text[:len(fmt) + 6].strip(), fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _quartile_gap(rows, field):
    vals = sorted([r for r in rows if r.get(field) is not None],
                  key=lambda r: r[field])
    if len(vals) < 6:
        return None
    q = max(1, len(vals) // 4)
    low = statistics.mean(r[field] for r in vals[:q])
    high = statistics.mean(r[field] for r in vals[-q:])
    return low, high, vals[:q], len(vals)


def _recommendations(rows, metrics, mapping):
    actions = []
    gap = _quartile_gap([r for r in rows if r.get("impressions")], "ctr") \
        if "ctr" in mapping else None
    if gap and gap[1] > gap[0] * 1.25:
        low, high, low_rows, n = gap
        actions.append({
            "priority": "high", "area": "Title and thumbnail (CTR)",
            "finding": f"Your higher-CTR group averages {high:.2f}% vs {low:.2f}% in the lower group.",
            "action": "Review thumbnail promise and title clarity of the lower group; test one packaging change at a time.",
            "evidence": f"Within-channel quartile comparison from {n} rows. Examples: "
                        + ", ".join((r.get('title') or 'Untitled')[:48] for r in low_rows[:2]),
            "effort": "medium"})
    gap = _quartile_gap(rows, "avg_percentage_viewed") \
        if "avg_percentage_viewed" in mapping else None
    if gap and gap[1] > gap[0] + 5:
        low, high, _, n = gap
        actions.append({
            "priority": "high", "area": "Audience retention",
            "finding": f"Strongest retention quartile averages {high:.1f}% viewed vs {low:.1f}% in the weakest.",
            "action": "Compare opening 30 seconds and time-to-payoff; cut long intros where evidence supports it.",
            "evidence": f"Within-channel quartile comparison from {n} rows; not a universal benchmark.",
            "effort": "medium"})
    gap_days = metrics.get("median_days_between_uploads")
    if gap_days is not None and gap_days > 14:
        actions.append({
            "priority": "medium", "area": "Publishing workflow",
            "finding": f"Median gap between uploads in this export is {gap_days:.1f} days.",
            "action": "Pick a sustainable rhythm and batch research/script/editing.",
            "evidence": "Median gap from publish dates in this export; does not prove more uploads = more views.",
            "effort": "medium"})
    if not actions:
        actions.append({
            "priority": "medium", "area": "Data completeness",
            "finding": "Not enough comparable rows/metrics for a strong pattern yet.",
            "action": "Export 20+ video rows with Views, Impressions, CTR, Average view duration, Average percentage viewed, publish time.",
            "evidence": "Insufficient coverage is not evidence the channel is doing badly.",
            "effort": "low"})
    for act in actions:
        # CSV salah creator ke apne export se banti hai = aapke data se.
        # Sirf "data kam hai" wali salah aam salah hai.
        act["evidence_label"] = ("general_tip"
                                 if act["area"] == "Data completeness"
                                 else "from_your_data")
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(actions, key=lambda x: order.get(x["priority"], 9))[:6]
