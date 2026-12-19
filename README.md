# YouTube Channel Analyzer 📊

**Apne YouTube channel ki sehat jaancho — bina API key, bina login, sirf public data se.**

Give it any YouTube channel handle or URL. It fetches public data, scores the
channel out of 100, and tells you — in simple Hindi or English — how the
channel is doing and exactly what to improve. Every suggestion is tied to a
measured number from your own channel, not generic advice.

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![API key](https://img.shields.io/badge/API%20key-not%20needed-brightgreen)

## What it checks

- **Subscribers, views** — average, median, best and weakest video
- **Upload habit** — videos per week, average gap, longest gap, last upload
- **Shorts vs long videos** — count ratio and average views of each
- **Growth signal** — latest 10 videos vs the previous 10
- **Titles** — length, numbers, questions, Hindi/English mix, repeated words
- **Best upload day** — from your own posting history
- **Scores /100** — Activity, Consistency, Packaging, Performance, overall grade
- **Data-driven suggestions** — e.g. *"Shorts average 100 views vs 52 for long
  videos (1.9x). Make more Shorts…"*

Output: `report.md` + a phone-friendly `report.html` + a console summary.

## Install

```bash
git clone https://github.com/Mallllllsn/youtube-channel-analyzer.git
cd youtube-channel-analyzer
pip install -r requirements.txt
```

Requires Python 3.9+. The only dependency is
[yt-dlp](https://github.com/yt-dlp/yt-dlp), which reads public YouTube pages.
No YouTube API key, no Google account, no login.

## Usage

```bash
# Hindi report (default), last 30 videos
python analyze.py @PawanKosh

# English report, last 20 videos, save reports in a folder
python analyze.py @MrBeast --videos 20 --lang en --out reports/

# Full URL or channel ID also works
python analyze.py https://www.youtube.com/@PawanKosh --lang hi
```

| Option | Meaning | Default |
|---|---|---|
| `--videos N` | How many recent videos to analyze | `30` |
| `--lang hi\|en` | Report language (Hindi mix / English) | `hi` |
| `--out DIR` | Folder for `report.md` / `report.html` | current folder |
| `--no-enrich` | Faster flat-only mode (no timestamps/likes) | off |

## Example output

Real run on a small new channel (15 subscribers) — full report in
[`examples/sample-report.md`](examples/sample-report.md):

```text
=== पवन कोश ===
Subscribers : 15
Video jaache: 22  (Shorts 16 / Lambe 6)
Average views: 87.5   Median: 70.5
Score       : 75/100 (Grade B)
  Activity 100 | Consistency 47 | Packaging 70 | Performance 76

Pehle 3 sudhaar:
  1. Average views (87.5) subscribers (15) se zyada hain — ye achha signal
     hai, video naye logo tak ja raha hai. Jo topic sabse zyada chala,
     usi par series banao.
  2. Taaza 10 video ke average views (96.1) pehle ke 10 (73.6) se 31%
     badhe hain — sahi disha hai, yahi format aur topic jaari rakho.
  3. 22 title me sirf 0 me number hai. Number wale title (jaise
     '5 galtiyan', '7 din me') zyada click hote hain.
```

## Hindi me samjho 🇮🇳

Ye tool kisi bhi YouTube channel ka **public data** padh kar batata hai ki
channel kaisa kar raha hai aur kya sudharna hai:

- Channel ko **100 me se score** milta hai (Activity, Consistency,
  Packaging, Performance).
- Har salah ke peeche **asli number** hota hai — jaise Shorts ke views lambe
  video se kitne guna zyada hain, upload me sabse lamba gap kitna raha,
  title me number hai ya nahi.
- Report Hindi (default) ya English me milti hai, phone par khulne wali
  HTML file ke saath.
- **API key nahi chahiye, login nahi chahiye.** Bas channel ka naam do:

```bash
python analyze.py @ApnaChannelNaam
```

## How it works

1. `yt-dlp` fetches the channel's `/videos` and `/shorts` tabs (flat, fast).
2. Recent videos are enriched in parallel for timestamps, likes and the
   subscriber count. Missing fields are handled gracefully — the tool never
   crashes on partial data.
3. Pure-Python statistics compute the scores and suggestions.
4. Reports are written as Markdown and styled HTML.

**Limits, honestly:** this uses public data only. Private analytics — CTR,
watch time, audience retention, traffic sources — are not available without
the channel owner's login, so they are not in the report. View counts of very
new videos are still growing, so the growth signal includes that caveat.

## Contribute 🙌

**Issues and pull requests are welcome — aao, ise aur achha banao!**

This project is meant to grow with the community. Ideas already on the roadmap:

- [ ] Thumbnail analysis (text amount, faces, contrast)
- [ ] Compare two channels side by side
- [ ] Track a channel over time (save history, show trend graph)
- [ ] More report languages (Tamil, Telugu, Bengali, Marathi…)
- [ ] CSV/JSON export of the raw numbers
- [ ] Web version — paste a handle in the browser, get the report
- [ ] Better scoring tuned with real channel data

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to start, including a list of
good first issues. Found a bug or have an idea? Open an issue — even a
one-line suggestion helps.

## License

MIT — free to use, copy and improve. See [LICENSE](LICENSE).

Made by **Toro** 🐂
