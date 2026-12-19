# Implementation Plan — YouTube Channel Analyzer (by Toro) v2

Goal: upgrade this existing repo (not a new project) into a fuller open-source
YouTube analytics product by merging in the strengths of CreatorLens
(Studio CSV deep audit) and adding web app, competitor comparison,
title/thumbnail analysis, a 30-day growth plan, history and PDF reports.

## Code audit of both sources

### This repo (Toro analyzer) — keep
- `analyze.py` (948 lines): yt-dlp public fetch (`fetch_channel`, both
  /videos + /shorts tabs, parallel enrich), `analyze()` scores
  (Activity/Consistency/Packaging/Performance + overall/grade),
  Hindi/English suggestions, Markdown/HTML report, CLI.
- Strengths: works today on any channel, no API key, Hindi report,
  Shorts vs long, real tested examples.
- Flaws found in review (fixed in v2):
  1. Growth compared recent-10 vs previous-10 raw views — newer videos
     are younger, so the comparison is age-biased. → views/day normalized.
  2. "Best upload day" claimed from raw mean views with tiny samples.
     → only shown with >= 3 videos on that day, labeled weak evidence.
  3. Score had no published formula/evidence. → every component now
     returns formula + evidence numbers (`docs/SCORING.md`).
  4. No thumbnail check, no web UI, no CSV/private metrics, no tests.

### CreatorLens starter — bring in
- `csv_analyzer.py`: Studio CSV parsing, weighted CTR, retention
  quartiles, evidence-backed recommendations, missing != zero.
- Docs: product spec, scoring model, YouTube compliance notes.
- Flaws fixed while importing:
  1. Studio "Total" row was counted as a video (double counting).
     → total/summary rows are detected and excluded, count reported.
  2. English-only column names. → Hindi Studio headers supported.
  3. pandas dependency for a simple CSV job. → stdlib `csv` module.
  4. Public audit was gated off. → this repo's public engine fills it.

## Architecture (v2)

```
analyze.py                  CLI (unchanged interface, still works)
backend/
  app.py                    FastAPI app, serves API + static frontend
  analyzer/
    public_engine.py        wraps analyze.py fetch/analyze, JSON-safe,
                            age-normalized growth, score transparency
    csv_engine.py           Studio CSV audit (EN + Hindi headers,
                            Total-row exclusion, weighted CTR, retention)
    titles.py               title scoring + thumbnail basic checks
    doctor.py               rule-based Channel Doctor + 30-day plan
    history.py              SQLite saved audits (opt-in)
    pdf_report.py           PDF download (reportlab)
    i18n.py                 hi / hinglish / en strings
frontend/static/index.html  mobile-first single page, 4 tabs, lang switch
tests/                      pytest: csv, titles, scoring, API health
docs/ARCHITECTURE.md, docs/SCORING.md
examples/sample-studio-report.csv
```

## Phases
1. ✅ v2 (this change): all of the above, tests, real run on a live
   channel + sample CSV, competitor, history, PDF.
2. Next: official YouTube Data API adapter (policy-compliant path,
   documented in README), column-mapping UI for odd CSVs, traffic-source
   and subscriber-conversion analysis, charts.
3. Later: hosted demo, accounts (opt-in), scheduled re-audits, LLM
   explanation hook (env key, off by default — `CREATORLENS_LLM_KEY`).

## Rules kept
- Brand: Toro only. MIT license. No personal data in repo.
- Every recommendation carries measured evidence; weak evidence is
  labeled weak. No fake "AI" claims — Doctor is rule-based and says so.
- Public data via yt-dlp is for personal/open-source use; CSV data is
  the creator's own export. Official API path documented for services.
