#!/usr/bin/env bash
# YouTube Channel Analyzer by Toro — Mac/Linux start
# Usage:  ./start.sh        (browser apne aap khul jayega)
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  exec python3 run.py "$@"
elif command -v python >/dev/null 2>&1; then
  exec python run.py "$@"
else
  echo "Python nahi mila. Pehle https://www.python.org se Python 3.10+ install karo,"
  echo "phir dobara ./start.sh chalao."
  exit 1
fi
