#!/usr/bin/env bash
# Linux / macOS launcher
cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt
if [ ! -f .env ]; then cp .env.example .env; echo ">> Created .env — open it and add your DISCORD_TOKEN, then run this again."; exit 1; fi
python3 bot.py
