#!/usr/bin/env bash
# ============================================================
#  Start the bot detached, with no terminal attached (Linux/macOS)
#  Output goes to logs/bot.log  ·  stop with ./stop.sh
# ============================================================
cd "$(dirname "$0")" || exit 1

if [ ! -f .env ]; then
  cp .env.example .env 2>/dev/null
  echo ">> Created .env - add your DISCORD_TOKEN and OWNER_ID, then run this again."
  exit 1
fi

if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo ">> Bot already running (PID $(cat bot.pid)). Use ./stop.sh first."
  exit 1
fi

mkdir -p logs
# nohup + setsid fully detaches it from this terminal
setsid nohup python3 bot.py >> logs/stdout.log 2>&1 < /dev/null &
echo $! > bot.pid
sleep 1
echo ">> Bot started in the background (PID $(cat bot.pid))."
echo ">> Watch it with:  tail -f logs/bot.log"
echo ">> Stop it with :  ./stop.sh"
