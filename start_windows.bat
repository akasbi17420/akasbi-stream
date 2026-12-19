@echo off
REM Akasbi Stream — Windows launcher  ·  (c) Mouhssine Akasbi · MIT
chcp 65001 >nul
title Akasbi Stream
cd /d "%~dp0"
netstat -ano | findstr /R /C:"127.0.0.1:8765 .*LISTENING" >nul && (echo Akasbi Stream is already running & timeout /t 2 >nul & exit)
if not exist .venv (
  echo [1/3] Creating Python environment...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
fc /b requirements.txt .venv\req.txt >nul 2>&1 || (echo [2/3] Installing libraries... & .venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt && copy /y requirements.txt .venv\req.txt >nul)
if exist ffmpeg\ffmpeg.exe goto run
where ffmpeg >nul 2>&1 && goto run
echo [3/3] Downloading FFmpeg (~100 MB, gyan.dev)...
if not exist ffmpeg mkdir ffmpeg
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile 'ffmpeg\ff.zip'; Expand-Archive 'ffmpeg\ff.zip' 'ffmpeg\tmp' -Force; $f = Get-ChildItem 'ffmpeg\tmp' -Recurse -Filter ffmpeg.exe | Select-Object -First 1; Copy-Item $f.FullName 'ffmpeg\'; Remove-Item 'ffmpeg\ff.zip','ffmpeg\tmp' -Recurse -Force"
:run
echo.
echo Akasbi Stream: http://127.0.0.1:8765
.venv\Scripts\python app.py %*
pause
