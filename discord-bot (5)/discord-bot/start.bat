@echo off
REM Windows launcher - double click this file
cd /d "%~dp0"
python -m pip install -r requirements.txt
if not exist .env (
  copy .env.example .env
  echo.
  echo ^>^> Created .env - open it in Notepad, add your DISCORD_TOKEN, then run this again.
  pause
  exit /b
)
python bot.py
pause
