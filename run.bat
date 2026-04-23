@echo off
REM MiMo TTS Studio · 快速启动
python app.py
if errorlevel 1 (
    echo.
    echo 启动失败，请先安装依赖: pip install -r requirements.txt
    pause
)
