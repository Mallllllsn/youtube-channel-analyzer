# Architecture

- `analyze.py` — v1 CLI + public fetch/analyze core (reused, not rewritten).
- `backend/app.py` — FastAPI: API endpoints + serves the static frontend.
- `backend/analyzer/public_engine.py` — wraps the CLI core; age-normalized
  growth, weak-evidence upload day, score transparency, competitor audit.
- `backend/analyzer/csv_engine.py` — Studio CSV audit (stdlib csv; English
  + Hindi headers; Total-row exclusion; weighted CTR; retention quartiles).
- `backend/analyzer/titles.py` — title scoring; thumbnail brightness/
  contrast/resolution via Pillow (degrades gracefully if download blocked).
- `backend/analyzer/doctor.py` — rule-based Channel Doctor + 30-day plan.
  Optional LLM hook via `CREATORLENS_LLM_KEY`, off by default.
- `backend/analyzer/history.py` — SQLite saved audits, opt-in (`save=true`).
- `backend/analyzer/pdf_report.py` — PDF via reportlab (Devanagari font
  used when available on the system, else Helvetica).
- `frontend/static/index.html` — mobile-first single page, no build step,
  Hindi/Hinglish/English switch, 4 tabs.
- `tests/test_v2.py` — CSV (Total row, Hindi headers), titles, scoring,
  doctor, API health/CSV/history/PDF.
