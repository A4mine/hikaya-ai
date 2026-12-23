@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Hikaya AI - film
set ANIMATION=cutout
set TTS_BACKEND=auto
set DIRECTOR=rules
set PYTHONIOENCODING=utf-8
echo === 1/2 Installation des bibliotheques ===
python -m pip install -q requests python-dotenv edge-tts pillow numpy imageio-ffmpeg moviepy arabic-reshaper python-bidi "google-genai>=2.25" groq
echo === 2/2 Creation du film (3 a 8 minutes) ===
python run_cli.py stories\hdidan_khobz.txt > film_log.txt 2>&1
if errorlevel 1 echo ERREUR : regarder film_log.txt
type film_log.txt
for /f "delims=" %%d in ('dir outputs /b /ad /o-d') do (
  if exist "outputs\%%d\final_cutout.mp4" start "" "outputs\%%d\final_cutout.mp4"
  goto fin
)
:fin
pause
