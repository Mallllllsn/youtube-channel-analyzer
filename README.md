# YouTube Channel Analyzer 📊 — by Toro

**किसी भी channel की झटपट जाँच + अपने Studio CSV की गहरी जाँच — हिंदी, Hinglish या English में।**

Two audits in one open-source tool:

1. **Public Audit** — give any channel handle/URL. Public data (yt-dlp, no
   API key) → score /100 with published formulas, Shorts vs long,
   age-normalized growth (views/day), title & thumbnail checks, Channel
   Doctor recommendations and a 30-day growth plan.
2. **CSV Deep Audit** — upload your own YouTube Studio CSV export →
   CTR, retention, watch time, impressions, weighted CTR, quartile
   comparisons. English **and Hindi** Studio headers supported; the
   Studio "Total" row is excluded so nothing double-counts.

Plus: **competitor comparison** (2–3 channels), **saved history**
(SQLite, opt-in), **PDF report download**, and a **mobile-first web app**.

> यह score हमारे तय नियमों से बना है, YouTube का आधिकारिक formula नहीं।
> हर score के पीछे formula और सबूत दिखता है (`docs/SCORING.md`)।
> Channel Doctor नियम-आधारित (rule-based) है — झूठा "AI" दावा नहीं।

## Quick start (web app)

```bash
git clone https://github.com/Mallllllsn/youtube-channel-analyzer
cd youtube-channel-analyzer
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app:app --host 0.0.0.0 --port 8000
# open http://localhost:8000  (phone par bhi chalega)
```

Docker: `docker build -t analyzer . && docker run -p 8000:8000 analyzer`

## CLI (original v1, still works)

```bash
python analyze.py @PawanKosh --videos 30 --lang hi
# -> report.md + report.html + console summary
```

## API

| Endpoint | What |
|---|---|
| `GET /health` | status |
| `POST /api/public-audit` `{channel, lang, videos, save}` | public audit JSON |
| `POST /api/csv-audit` (multipart `file`, `lang`, `save`) | Studio CSV audit |
| `POST /api/competitor` `{channels:[...], lang}` | compare 2–3 channels |
| `GET /api/history` | saved audits (opt-in only) |
| `GET /api/history/{id}/pdf` | PDF report download |

`lang`: `hi` (हिंदी) · `hinglish` · `en`.

Try the CSV audit with `examples/sample-studio-report.csv`.
How to export yours: YouTube Studio → Analytics → Advanced Mode →
Export current view (content/video report with Views, Impressions,
CTR, Average view duration, Average percentage viewed, publish time).

## Tests

```bash
pip install -r requirements-dev.txt   # or: pip install pytest httpx
pytest -q
```

## YouTube policy note

- Public audit reads public pages via yt-dlp — for personal/open-source
  use. If you run this as a public service, use the official YouTube
  Data API path instead and complete YouTube's developer policy /
  compliance review before offering derived scores from API data.
- CSV audit only processes the file the creator uploads; nothing is
  saved unless `save=true`, and saved history stays in your own SQLite.
- This project is not affiliated with YouTube or Google and promises
  no views, subscribers or revenue. Weak evidence is labelled weak.

## Roadmap / contribute

See `IMPLEMENTATION_PLAN.md`. Contributors welcome — good first issues:
official API adapter, column-mapping UI, traffic-source analysis,
charts, more languages. See `CONTRIBUTING.md`.

## License

MIT — see `LICENSE`. By **Toro**.
