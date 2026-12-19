#!/usr/bin/env python3
"""One-command start — YouTube Channel Analyzer by Toro.

Usage (no coding needed):
    python run.py

What it does, automatically:
  1. Creates a private .venv folder (first time only).
  2. Installs the needed packages into it (first time only).
  3. Starts the web app and opens it in your browser.

Options:
    python run.py --port 8080     use another port
    python run.py --no-browser    do not open the browser
    python run.py --host 0.0.0.0  allow phone on same Wi-Fi to open it
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
STAMP = VENV / ".deps-installed"


def venv_python() -> Path:
    if os.name == "nt":  # Windows
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def say(msg: str) -> None:
    print(msg, flush=True)


def ensure_venv() -> Path:
    py = venv_python()
    if py.exists():
        return py
    say("First time setup: creating .venv ... (ek baar hi hoga)")
    subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    return venv_python()


def ensure_deps(py: Path) -> None:
    # Reinstall only when requirements.txt changed since last install.
    stamp_value = str(REQUIREMENTS.stat().st_mtime_ns)
    if STAMP.exists() and STAMP.read_text().strip() == stamp_value:
        return
    say("Installing packages ... (first time only, 1-2 minute lag sakte hain)")
    subprocess.check_call([str(py), "-m", "pip", "install", "--upgrade", "pip",
                           "--quiet"])
    subprocess.check_call([str(py), "-m", "pip", "install", "-r",
                           str(REQUIREMENTS)])
    STAMP.write_text(stamp_value)


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        if port_free(port):
            return port
    return preferred


def open_browser_when_ready(url: str) -> None:
    def _wait() -> None:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/health", timeout=1)
                webbrowser.open(url)
                return
            except Exception:
                time.sleep(0.5)
    threading.Thread(target=_wait, daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Start YouTube Channel Analyzer (by Toro)")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--host", default="127.0.0.1",
                        help="127.0.0.1 = only this computer (default). "
                             "0.0.0.0 = phone on same Wi-Fi too.")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if sys.version_info < (3, 10):
        say("Python 3.10 ya usse naya chahiye. https://www.python.org se "
            "install karke phir try karo.")
        return 1

    # If we are not already inside the project venv, set it up and re-run.
    # (Compare sys.prefix, not the executable path: venv python is often a
    # symlink to the system python, so resolved paths look identical.)
    in_project_venv = Path(sys.prefix).resolve() == VENV.resolve()
    if not in_project_venv and os.environ.get("ANALYZER_IN_VENV") != "1":
        py = ensure_venv()
        ensure_deps(py)
        env = dict(os.environ, ANALYZER_IN_VENV="1")
        return subprocess.call([str(py), str(Path(__file__).resolve()),
                                *sys.argv[1:]], cwd=ROOT, env=env)

    port = pick_port(args.port)
    url = f"http://localhost:{port}"
    say("")
    say("=" * 56)
    say("  YouTube Channel Analyzer — by Toro")
    say(f"  Open this in your browser:  {url}")
    say("  Band karne ke liye: Ctrl + C")
    say("=" * 56)
    say("")
    if not args.no_browser:
        open_browser_when_ready(url)

    os.chdir(ROOT)
    cmd = [sys.executable, "-m", "uvicorn", "backend.app:app",
           "--host", args.host, "--port", str(port)]
    try:
        return subprocess.call(cmd, cwd=ROOT)
    except KeyboardInterrupt:
        say("\nBand ho gaya. Dhanyavaad!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
