# Put it online for free — so anyone can use it with one link

Goal: a public link like `https://your-app.onrender.com` that anyone can
open on their phone. No install, no coding for the visitor.

> ⚠️ Policy note first: the Public Audit reads public pages via yt-dlp.
> That is fine for personal/open-source use. Before running a busy
> public service, read the policy note in `README.md` — the official
> YouTube Data API path + YouTube compliance review is the safe route
> for a public service. The CSV audit (creator's own file) has no such
> issue.

The repo already has a `Dockerfile`, so every option below is mostly
"connect GitHub → deploy". The app must listen on the port the host
gives (`$PORT`). `run.py` already reads `PORT`; the Dockerfile command
uses port 8000 — on hosts that inject `$PORT`, use the start command
shown per host below.

---

## Option 1 — Hugging Face Spaces (free, easiest for demos)

1. Create a free account at https://huggingface.co
2. **New Space** → name it e.g. `youtube-channel-analyzer` →
   SDK: **Docker** → visibility: Public.
3. In the Space, **Files → Add file**, upload this whole repo
   (or connect the GitHub repo if your account offers it).
4. Hugging Face builds the `Dockerfile` automatically.
   Spaces expect port **7860**, so set the Space variable / change the
   Dockerfile `CMD` port to `7860`:
   `CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "7860"]`
5. Wait for "Running", then share the Space link. Anyone can open it.

Good for: demos and community use. Free CPU Spaces sleep when idle and
wake on first visit (first load can take a minute).

## Option 2 — Render (free tier)

1. Create a free account at https://render.com
2. **New → Web Service** → connect GitHub repo
   `Mallllllsn/youtube-channel-analyzer` (or your fork).
3. Runtime: **Docker** (Render finds the `Dockerfile`), or Python with:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn backend.app:app --host 0.0.0.0 --port $PORT`
4. Instance type: **Free** → Create Web Service.
5. Share the `https://….onrender.com` link.

Free services sleep after inactivity; first visit wakes them (~1 min).

## Option 3 — Railway

1. Create an account at https://railway.app (trial/free credits vary).
2. **New Project → Deploy from GitHub repo** → pick this repo.
3. Railway detects the `Dockerfile`. Set start command if asked:
   `uvicorn backend.app:app --host 0.0.0.0 --port $PORT`
4. **Settings → Networking → Generate Domain**, share that link.

## Option 4 — Your own computer / phone on same Wi-Fi (no hosting)

```bash
python run.py --host 0.0.0.0
```

Then open `http://<computer-ip>:8000` on the phone (same Wi-Fi).

---

## After deploying, check these 3 things

1. Open the link → first screen loads on phone.
2. Tap the example button (`@PawanKosh`) → score report appears.
3. CSV tab → "Download sample CSV" works, and "Try with sample"
   shows a report.

## Notes

- Saved history uses SQLite on the server disk; on free hosts the disk
  resets on redeploy, so history is best-effort there. That is fine —
  audits themselves need no storage.
- Never put API keys in the repo. If you add the optional LLM hook,
  set its key as a host environment variable / secret.
