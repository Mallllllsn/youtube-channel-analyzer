import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.analyzer.csv_engine import analyze_csv_bytes
from backend.analyzer.doctor import doctor_public
from backend.analyzer.public_engine import score_transparency
from backend.analyzer.titles import score_title

SAMPLE = (Path(__file__).resolve().parents[1]
          / "examples" / "sample-studio-report.csv")


def test_sample_csv_core_metrics():
    r = analyze_csv_bytes(SAMPLE.read_bytes(), "sample.csv")
    assert r["metrics"]["video_rows"] == 10
    assert r["metrics"]["weighted_ctr_percent"] is not None
    assert r["metrics"]["mean_avg_percentage_viewed"] is not None
    assert r["recommendations"]


def test_total_row_not_double_counted():
    csv = (b"Video title,Views,Impressions,Impressions click-through rate (%)\n"
           b"Total,3000,30000,5.0%\n"
           b"Video A,1000,10000,4.0%\n"
           b"Video B,2000,20000,6.0%\n")
    r = analyze_csv_bytes(csv)
    assert r["metrics"]["video_rows"] == 2
    assert r["metrics"]["total_rows_excluded"] == 1
    assert r["metrics"]["total_views_in_export"] == 3000  # not 6000


def test_hindi_headers():
    csv = ("वीडियो शीर्षक,व्यूज़,इंप्रेशन,इंप्रेशन क्लिक-थ्रू रेट\n"
           "पहला वीडियो,500,5000,4.5%\n"
           "दूसरा वीडियो,1500,9000,6.5%\n").encode("utf-8")
    r = analyze_csv_bytes(csv)
    assert r["metrics"]["video_rows"] == 2
    assert r["metrics"]["total_views_in_export"] == 2000
    assert "ctr" in r["coverage"]["detected_columns"]


def test_missing_metrics_not_zero():
    csv = b"Video title,Views\nA,100\nB,200\n"
    r = analyze_csv_bytes(csv)
    assert r["metrics"]["weighted_ctr_percent"] is None
    assert "ctr" in r["coverage"]["missing_recommended_columns"]


def test_title_scoring():
    good = score_title("5 galtiyan jo har naya YouTuber karta hai?")
    bad = score_title("VIDEO")
    assert good["score"] > bad["score"]
    assert score_title("")["score"] == 0
    mixed = score_title("हनुमान चालीसा Hanuman Chalisa with lyrics")
    assert mixed["language"] == "mixed"


def _fake_analysis():
    return {
        "scores": {"activity": 80, "consistency": 60, "packaging": 45,
                   "performance": 70, "overall": 64, "grade": "C"},
        "last_upload_days": 1.0, "videos_per_week": 3.0,
        "max_gap_days": 20.0, "avg_gap_days": 3.0,
        "avg_title_len": 95.0, "with_number": 1, "with_question": 0,
        "caps_titles": 0, "repeated_words": [],
        "avg_views": 100.0, "subs": 15, "views_per_sub": 6.6,
        "growth_pct": 10.0, "growth_views_per_day_pct": -30.0,
        "short_avg_views": 200.0, "long_avg_views": 50.0,
        "n_shorts": 5, "n_longs": 5,
    }


def test_score_transparency_has_formula_and_evidence():
    rows = score_transparency(_fake_analysis())
    assert len(rows) == 5
    assert all(r["formula"] and "evidence" in r for r in rows)
    overall = [r for r in rows if r["component"] == "overall"][0]
    assert "0.25*activity" in overall["formula"]


def test_doctor_rule_based_with_plan():
    d = doctor_public(_fake_analysis(), lang="hi")
    assert d["rule_based"] is True
    assert d["recommendations"]
    assert all(r["evidence"] for r in d["recommendations"])
    assert len(d["plan_30_days"]["weeks"]) == 4


def test_api_health_and_csv_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYZER_DB", str(tmp_path / "h.db"))
    import importlib
    from backend.analyzer import history
    importlib.reload(history)
    from fastapi.testclient import TestClient
    from backend.app import app
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    with open(SAMPLE, "rb") as fh:
        r = client.post("/api/csv-audit",
                        files={"file": ("sample.csv", fh, "text/csv")},
                        data={"lang": "hi", "save": "true"})
    assert r.status_code == 200, r.text
    saved_id = r.json()["saved_id"]
    items = client.get("/api/history").json()["items"]
    assert any(i["id"] == saved_id for i in items)
    pdf = client.get(f"/api/history/{saved_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    assert client.get("/").status_code == 200


def test_sample_csv_download_endpoint():
    from fastapi.testclient import TestClient
    from backend.app import app
    client = TestClient(app)
    r = client.get("/api/sample-csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert b"Video title" in r.content
    # the downloaded sample must itself pass the CSV audit
    r2 = client.post("/api/csv-audit",
                     files={"file": ("sample.csv", r.content, "text/csv")},
                     data={"lang": "en", "save": "false"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["metrics"]["video_rows"] == 10
