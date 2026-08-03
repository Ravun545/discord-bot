@echo off
REM ============================================================
REM  STOP the hidden bot process (Windows)
REM ============================================================
title Stop Bot
echo Looking for a running bot...

set FOUND=0

REM Kill any python/pythonw process whose command line contains bot.py
for /f "skip=1 tokens=1 delims=," %%P in ('wmic process where "(name='pythonw.exe' or name='python.exe') and CommandLine like '%%bot.py%%'" get ProcessId /format:csv 2^>nul') do (
    for /f "tokens=2 delims=," %%Q in ("%%P") do (
        if not "%%Q"=="" (
            taskkill /PID %%Q /F >nul 2>&1
            echo   Stopped process %%Q
            set FOUND=1
        )
    )
)

REM Fallback: use the pid file the bot writes on startup
if exist "%~dp0bot.pid" (
    set /p BOTPID=<"%~dp0bot.pid"
    taskkill /PID %BOTPID% /F >nul 2>&1
    del "%~dp0bot.pid" >nul 2>&1
)

echo.
if "%FOUND%"=="1" (echo Bot stopped.) else (echo No running bot was found.)
echo.
timeout /t 3 >nul
