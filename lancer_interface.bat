@echo off
chcp 65001 >nul
title Hikaya AI - interface (ne pas fermer)
cd /d "%~dp0"
set ANIMATION=cutout
set TTS_BACKEND=auto
set DIRECTOR=rules
set PYTHONIOENCODING=utf-8
if not exist ".deps_ok" (
  echo === Installation des bibliotheques, une seule fois ===
  python -m pip install -q -r requirements.txt && echo ok> .deps_ok
)
python start_interface.py
pause
