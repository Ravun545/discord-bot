#!/usr/bin/env bash
# Stop the detached bot (Linux/macOS)
cd "$(dirname "$0")" || exit 1

if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  kill "$(cat bot.pid)" && echo ">> Stopped bot (PID $(cat bot.pid))."
  rm -f bot.pid
  exit 0
fi

PIDS=$(pgrep -f "python3? bot.py")
if [ -n "$PIDS" ]; then
  echo "$PIDS" | xargs kill && echo ">> Stopped bot."
else
  echo ">> No running bot found."
fi
rm -f bot.pid
