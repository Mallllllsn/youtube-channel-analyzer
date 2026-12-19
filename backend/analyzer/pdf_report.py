"""Simple PDF report from an audit dict (reportlab)."""
from __future__ import annotations

import io
import os

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

_FONT = "Helvetica"
for candidate in (
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        os.environ.get("ANALYZER_PDF_FONT", "")):
    if candidate and os.path.exists(candidate):
        try:
            pdfmetrics.registerFont(TTFont("Devanagari", candidate))
            _FONT = "Devanagari"
            break
        except Exception:
            pass


def audit_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 18 * mm

    def line(text, size=11, dy=7 * mm, bold=False):
        nonlocal y
        if y < 18 * mm:
            c.showPage(); y = height - 18 * mm
        c.setFont(_FONT, size)
        # crude wrap at ~95 chars
        text = str(text)
        while len(text) > 95:
            c.drawString(15 * mm, y, text[:95]); y -= dy; text = text[95:]
            if y < 18 * mm:
                c.showPage(); y = height - 18 * mm
                c.setFont(_FONT, size)
        c.drawString(15 * mm, y, text); y -= dy

    line("YouTube Channel Analyzer — by Toro", 16, 10 * mm)
    kind = payload.get("kind", "audit")
    line(f"Report: {kind}")
    if kind == "public_audit":
        a = payload.get("analysis", {}); s = a.get("scores", {})
        line(f"Channel: {payload.get('channel_name') or payload.get('channel_input')}")
        line(f"Subscribers: {payload.get('subscribers')}  Videos analyzed: {payload.get('videos_analyzed')}")
        line(f"Score: {s.get('overall')}/100  Grade: {s.get('grade')}")
        line(f"Avg views: {a.get('avg_views')}  Shorts avg: {a.get('short_avg_views')}  Long avg: {a.get('long_avg_views')}")
        line(f"Growth (views/day, age-normalized): {payload.get('growth_views_per_day_pct')}%")
        line("")
        line("Score transparency:", 13)
        for row in payload.get("score_transparency", []):
            line(f"- {row['component']}: {row['score']}/100 — {row['formula']}", 9, 5 * mm)
        doc = payload.get("doctor", {})
        line(""); line(doc.get("title", "Channel Doctor"), 13)
        for r in doc.get("recommendations", []):
            line(f"- {r['action']}  [{r['evidence']}]", 10, 6 * mm)
        plan = doc.get("plan_30_days", {})
        line(""); line(plan.get("title", "30-day plan"), 13)
        for w in plan.get("weeks", []):
            line(f"Week {w['week']}: {w['focus']} | Measure: {w['measure']}", 10, 6 * mm)
    elif kind == "csv_audit":
        m = payload.get("metrics", {})
        line(f"File: {payload.get('filename')}  Confidence: {payload.get('confidence')}")
        for k, v in m.items():
            line(f"- {k}: {v}", 10, 5.5 * mm)
        line(""); line("Recommendations:", 13)
        for r in payload.get("recommendations", []):
            line(f"- [{r['priority']}] {r['area']}: {r['finding']} {r['action']}", 10, 6 * mm)
    else:
        for ch in payload.get("channels", []):
            line(f"- {ch.get('channel')}: score {ch.get('overall_score')}/100, "
                 f"subs {ch.get('subscribers')}, avg views {ch.get('avg_views')}", 10, 6 * mm)
    line("")
    line(payload.get("disclaimer") or payload.get("note") or "", 9, 5 * mm)
    c.showPage(); c.save()
    return buf.getvalue()
