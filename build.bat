@echo off
chcp 65001 >nul 2>&1
title MiMo TTS Studio - Build

echo.
echo  ========================================
echo    MiMo TTS Studio - Build Tool
echo  ========================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.8+
    pause
    exit /b 1
)

echo [1/3] Installing dependencies...
pip install -r requirements.txt pyinstaller --quiet

echo [2/3] Building .exe ...
pyinstaller --onefile --windowed --name "MiMoTTS" --hidden-import pygame --hidden-import ttkbootstrap --hidden-import requests app.py

if errorlevel 1 (
    echo [ERROR] Build failed
    pause
    exit /b 1
)

echo.
echo [3/3] Done!
echo.
echo  Output: dist\MiMoTTS.exe
echo.
echo  Usage:
echo    1. Double-click MiMoTTS.exe
echo    2. Click the gear icon to set API Key
echo    3. Enter text, pick a style, click Generate
echo.
pause
