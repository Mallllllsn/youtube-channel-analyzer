"""Tests for external-review fixes (smooth consistency, median growth,
timezone best-day, missing-data null scores, evidence labels)."""
import py_compile
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import analyze as core
from backend.analyzer.csv_engine import analyze_csv_bytes
from backend.analyzer.doctor import doctor_public


def _video(i, ts=None, views=100, title=None, short=False):
    return {"id": f"vid{i:08d}", "title": title or f"Video number {i} title here",
            "view_count": views, "like_count": 5, "duration": 300,
            "timestamp": ts, "is_short": short, "is_short_tab": short,
            "tags": []}


def _data(videos, subs=1000):
    return {"url": "https://www.youtube.com/@x", "name": "X",
            "subscribers": subs, "videos": videos}


def test_all_sources_compile():
    for f in [ROOT / "analyze.py", ROOT / "run.py",
              *sorted((ROOT / "backend").rglob("*.py"))]:
        py_compile.compile(str(f), doraise=True)


def test_consistency_smooth_no_cliff():
    # 1-day gap change moves score only a little, everywhere
    for gap in range(0, 120):
        diff = abs(core.consistency_score(gap) - core.consistency_score(gap + 1))
        assert diff <= 3.5, (gap, diff)
    # monotonic decreasing
    scores = [core.consistency_score(g) for g in range(0, 200, 5)]
    assert scores == sorted(scores, reverse=True)
    assert core.consistency_score(2) == 95
    assert core.consistency_score(7) == 80


def test_median_growth_not_swung_by_one_viral():
    now = datetime.now(timezone.utc).timestamp()
    videos = []
    # recent 10: nine at 100 views, one viral 100000; previous 10: 100 each
    for i in range(10):
        videos.append(_video(i, ts=now - (i + 1) * 86400,
                             views=100000 if i == 0 else 100))
    for i in range(10, 20):
        videos.append(_video(i, ts=now - (i + 11) * 86400, views=100))
    a = core.analyze(_data(videos))
    # median raw growth ~0 despite the viral video
    assert abs(a["growth_pct"]) < 1
    assert a["growth_views_per_day_pct"] is not None


def test_best_day_timezone_ist_vs_utc():
    # 4 videos on Saturday 20:00 UTC = Sunday 01:30 IST
    # 2026-12-19 is a Saturday.
    ts = datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc).timestamp()
    videos = [_video(i, ts=ts - i * 7 * 86400, views=500) for i in range(4)]
    videos += [_video(10 + i, ts=ts - (i + 1) * 86400 - 3600, views=10)
               for i in range(4)]
    a_ist = core.analyze(_data(videos), tz="Asia/Kolkata")
    a_utc = core.analyze(_data(videos), tz="UTC")
    assert a_ist["best_day"] == 6   # Sunday in IST
    assert a_utc["best_day"] == 5   # Saturday in UTC
    assert a_ist["best_day_videos"] >= 4


def test_best_day_needs_four_videos():
    now = datetime.now(timezone.utc).timestamp()
    videos = [_video(i, ts=now - i * 86400, views=100) for i in range(6)]
    a = core.analyze(_data(videos))
    # no single weekday has 4 videos here
    if a["best_day"] is None:
        assert a["best_day_note"]
    sug = core.suggestions(a, "en")
    assert any("not enough data" in x or "Weak evidence" in x
               or "weak" in x.lower() for x in sug)


def test_missing_data_score_null_and_renormalized():
    # no timestamps at all -> activity & consistency null, not 50
    videos = [_video(i, ts=None, views=200) for i in range(8)]
    a = core.analyze(_data(videos))
    assert a["scores"]["activity"] is None
    assert a["scores"]["consistency"] is None
    assert set(a["missing_components"]) == {"activity", "consistency"}
    assert a["scores"]["overall"] is not None  # from packaging+performance
    # nothing at all -> overall null
    bare = _video(1, ts=None, views=None)
    bare["title"] = ""
    empty = core.analyze(_data([bare], subs=None))
    assert empty["scores"]["overall"] is None
    assert empty["scores"]["grade"] == "—"


def test_evidence_labels_on_suggestions():
    now = datetime.now(timezone.utc).timestamp()
    # few numbered titles, not enough for data claim -> general tip label
    videos = [_video(i, ts=now - i * 2 * 86400, views=100,
                     title="Roz ki aarti bhajan kirtan suno")
              for i in range(10)]
    a = core.analyze(_data(videos, subs=15))
    sug = core.suggestions(a, "hi")
    assert sug
    assert all(x.startswith("[आपके data से]") or x.startswith("[आम सलाह]")
               for x in sug)
    assert any(x.startswith("[आम सलाह]") and "number" in x for x in sug)
    # views>subs praise suppressed under 100 subs: no data-backed praise
    assert not any("achha signal" in x and x.startswith("[आपके data से]")
                   for x in sug)


def test_numbered_title_data_backed_when_proven():
    now = datetime.now(timezone.utc).timestamp()
    videos = []
    for i in range(4):
        videos.append(_video(i, ts=now - i * 86400, views=1000,
                             title=f"{i+3} galtiyan jo sab karte hain"))
    for i in range(4, 8):
        videos.append(_video(i, ts=now - i * 86400, views=100,
                             title="Aam baatein bina ank ke yahan"))
    a = core.analyze(_data(videos))
    sug = core.suggestions(a, "en")
    assert any(x.startswith("[From your data]") and "numbered" in x
               for x in sug)


def test_doctor_and_csv_evidence_labels():
    a = {"scores": {"packaging": 40, "overall": 60},
         "last_upload_days": 30, "max_gap_days": 20,
         "avg_title_len": 90, "growth_views_per_day_pct": None,
         "short_avg_views": None, "long_avg_views": None,
         "n_shorts": 0, "n_longs": 5}
    d = doctor_public(a, lang="hi")
    assert all(r["evidence_label"] in ("from_your_data", "general_tip")
               for r in d["recommendations"])
    assert all(r["evidence_label_text"] for r in d["recommendations"])
    sample = (ROOT / "examples" / "sample-studio-report.csv").read_bytes()
    r = analyze_csv_bytes(sample, "sample.csv")
    assert all(x["evidence_label"] in ("from_your_data", "general_tip")
               for x in r["recommendations"])


def test_shorts_tab_membership_beats_duration():
    # 45s video in /videos tab is NOT a Short; tab membership wins.
    v = _video(1, ts=1_700_000_000, views=10)
    v["duration"] = 45
    v["is_short_tab"] = False
    # simulate fetch_channel's rule directly via analyze input contract:
    v["is_short"] = bool(v["is_short_tab"])
    a = core.analyze(_data([v]))
    assert a["n_shorts"] == 0 and a["n_longs"] == 1


def test_fmt_indian_grouping():
    assert core.fmt(12345) == "12,345"
    assert core.fmt(1234567) == "12.35 lakh"
    assert core.fmt(None) == "—"
