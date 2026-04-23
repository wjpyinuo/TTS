@echo off
REM ─── MiMo TTS Studio · Windows 打包脚本 ───
REM 使用 PyInstaller 打包为单文件 .exe

echo.
echo  ╔══════════════════════════════════════╗
echo  ║   MiMo TTS Studio · 打包工具        ║
echo  ╚══════════════════════════════════════╝
echo.

REM 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

REM 安装依赖
echo [1/3] 安装依赖...
pip install -r requirements.txt pyinstaller --quiet

REM 打包
echo [2/3] 正在打包为 .exe ...
pyinstaller ^
    --onefile ^
    --windowed ^
    --name "MiMo TTS Studio" ^
    --icon NONE ^
    --add-data "README.md;." ^
    --hidden-import pygame ^
    --hidden-import ttkbootstrap ^
    --hidden-import requests ^
    app.py

if errorlevel 1 (
    echo [错误] 打包失败
    pause
    exit /b 1
)

echo.
echo [3/3] 打包完成!
echo.
echo  输出文件: dist\MiMo TTS Studio.exe
echo.
echo  使用方法:
echo    1. 双击运行 MiMo TTS Studio.exe
echo    2. 点击右上角 ⚙ 设置，输入 API Key
echo    3. 输入文本，选择风格，点击 生成语音
echo.
pause
