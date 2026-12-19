# Contributing — aao, saath me banate hain 🙌

Thanks for stopping by! This is a small open-source tool and every kind of
help counts — code, ideas, bug reports, translations, documentation.

**Issues aur pull requests dono ka swagat hai.** Hindi, Hinglish ya English —
jis bhasha me aaram ho, usi me likho.

## Quick start for contributors

```bash
git clone https://github.com/Mallllllsn/youtube-channel-analyzer.git
cd youtube-channel-analyzer
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
.venv/bin/python analyze.py @PawanKosh --videos 10
```

The whole tool is one file: `analyze.py`. Data fetching, statistics,
suggestions and report rendering are separate functions, so you can improve
one part without touching the rest.

## Good first issues

New here? These are small, self-contained and genuinely useful:

1. **New report language** — add Tamil/Telugu/Bengali/Marathi strings next to
   the Hindi/English ones in `suggestions()` and `verdict()`.
2. **CSV/JSON export** — a `--format csv` flag that also writes the raw
   per-video numbers.
3. **Title emoji check** — count titles with emojis and see if they correlate
   with views in the sample.
4. **Upload hour suggestion** — the data already collects upload hours;
   surface the best-performing hour in the report.
5. **README screenshots** — add a screenshot of `report.html` on a phone.
6. **Tests** — unit tests for `fmt()`, `normalize_channel_url()` and the
   scoring functions with fake data (no network needed).
7. **Description/hashtag analysis** — average hashtags per video, links in
   description, chapters present or not.

Bigger ideas (thumbnail analysis, channel comparison, history tracking, web
version) are listed in the README roadmap — open an issue first so we can
discuss the approach.

## Ground rules

- **No API keys, no login, no scraping behind walls.** Public data only —
  that is the point of this tool.
- **Every suggestion must cite a measured number.** Generic advice
  ("post consistently!") without the channel's own data does not go in.
- **Never crash on missing data.** View counts, likes and timestamps can be
  `None`; handle it and keep going.
- Keep it dependency-light: `yt-dlp` plus Python built-in modules.
- No personal data in code, examples or commits.

## Pull request checklist

- [ ] Ran the tool on at least one real channel and it completed
- [ ] Hindi and English reports both still work (`--lang hi` / `--lang en`)
- [ ] No new dependency without discussion in an issue first

Dhanyavaad! 🐂 — Toro

## v2 areas (good first issues)
- Official YouTube Data API adapter (policy-compliant path)
- CSV column-mapping UI for unusual Studio exports
- Traffic-source and subscriber-conversion analysis
- Charts in the web app, more report languages
- Every recommendation must carry measured evidence; weak evidence
  must be labelled weak. No fake AI claims.
