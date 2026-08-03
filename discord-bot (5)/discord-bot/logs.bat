@echo off
REM ============================================================
REM  Watch the bot's log live (since there is no console window)
REM  Close this window any time - it does NOT stop the bot.
REM ============================================================
title Bot Log
if not exist "%~dp0logs\bot.log" (
    echo No log file yet - start the bot first with start_hidden.vbs
    pause
    exit /b
)
echo Showing live log. Closing this window will NOT stop the bot.
echo ------------------------------------------------------------
powershell -NoProfile -Command "Get-Content -Path '%~dp0logs\bot.log' -Tail 40 -Wait"
