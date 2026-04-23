@echo off
chcp 65001 >nul 2>&1
title MiMo TTS Studio
python app.py
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to start. Run: pip install -r requirements.txt
    pause
)
