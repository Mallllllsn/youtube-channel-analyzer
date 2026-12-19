# YouTube Channel Analyzer 📊 — by Toro

## ▶️ Start in 3 steps — no coding needed

> **Type any channel name → get its score and what to fix.**
> Hindi, Hinglish or English. Works for any country.

### Step 1 — Download
Click the green **Code** button on GitHub → **Download ZIP** → unzip it.
(You need Python once: https://www.python.org — tick
"Add Python to PATH" while installing.)

### Step 2 — Double-click / one command
- **Windows:** double-click **`start.bat`**
- **Mac / Linux:** `./start.sh`
- Or anywhere: `python run.py`

First time it sets everything up by itself (1–2 minutes).
After that it starts in seconds.

### Step 3 — Use it
Your browser opens automatically. Type a channel name like
`@PawanKosh`, tap **Analyze**, read the score and fixes.
Not sure? Tap an **Example** button and watch it work.

![App screenshot](docs/screenshot.png)

---

## ▶️ 3 कदम में शुरू करो — coding की ज़रूरत नहीं

> **किसी भी channel का नाम डालो → score और सुधार की रिपोर्ट पाओ।**

1. **Download करो** — GitHub पर हरा **Code** बटन → **Download ZIP** → खोलो।
   (Python एक बार चाहिए: https://www.python.org — लगाते समय
   "Add Python to PATH" वाला box tick करना।)
2. **चलाओ** — Windows पर **`start.bat`** पर double-click,
   Mac/Linux पर `./start.sh`, या `python run.py`।
   पहली बार सब अपने आप लग जाएगा (1–2 मिनट), फिर हर बार तुरंत चलेगा।
3. **इस्तेमाल करो** — browser अपने आप खुलेगा। Channel का नाम डालो,
   **जाँच करो** दबाओ, score और सुधार पढ़ो। समझ न आए तो
   **उदाहरण** वाला बटन दबाकर देख लो।

---

## What it does

Two audits in one open-source tool:

1. **Public Audit** — give any channel handle/URL. Public data (yt-dlp, no
   API key) → score /100 with published formulas, Shorts vs long,
   age-normalized growth (views/day), title & thumbnail checks, Channel
   Doctor recommendations and a 30-day growth plan.
2. **CSV Deep Audit** — upload your own YouTube Studio CSV export →
   CTR, retention, watch time, impressions, weighted CTR, quartile
   comparisons. English **and Hindi** Studio headers supported; the
   Studio "Total" row is excluded so nothing double-counts.
   No file yet? The app has a **Download sample CSV** button and a
   **Try with sample** button.

Plus: **competitor comparison** (2–3 channels), **saved history**
(SQLite, opt-in), **PDF report download**, and a **mobile-first web app**.

> यह score हमारे तय नियमों से बना है, YouTube का आधिकारिक formula नहीं।
> हर score के पीछे formula और सबूत दिखता है (`docs/SCORING.md`)।
> Channel Doctor नियम-आधारित (rule-based) है — झूठा "AI" दावा नहीं।

## Put it online for free (one link for everyone)

Hugging Face Spaces, Render or Railway — step-by-step in
[`docs/DEPLOY.md`](docs/DEPLOY.md). A `Dockerfile` is included.

## For developers

```bash
git clone https://github.com/Mallllllsn/youtube-channel-analyzer
cd youtube-channel-analyzer
python run.py                 # venv + deps + server + browser, automatic
# or the manual way:
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

Docker: `docker build -t analyzer . && docker run -p 8000:8000 analyzer`
(the image respects `$PORT` for Render/Railway/Hugging Face).

CLI (original v1, still works):

```bash
python analyze.py @PawanKosh --videos 30 --lang hi
# -> report.md + report.html + console summary
```

### API

| Endpoint | What |
|---|---|
| `GET /health` | status |
| `POST /api/public-audit` `{channel, lang, videos, save}` | public audit JSON |
| `POST /api/csv-audit` (multipart `file`, `lang`, `save`) | Studio CSV audit |
| `GET /api/sample-csv` | download a sample Studio CSV to try |
| `POST /api/competitor` `{channels:[...], lang}` | compare 2–3 channels |
| `GET /api/history` | saved audits (opt-in only) |
| `GET /api/history/{id}/pdf` | PDF report download |

`lang`: `hi` (हिंदी) · `hinglish` · `en`.

How to export your Studio CSV: YouTube Studio → Analytics →
Advanced Mode → Export current view (content/video report with Views,
Impressions, CTR, Average view duration, Average percentage viewed,
publish time).

### Tests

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
