@echo off
cd /d "%~dp0worker"
set ALLOWED_ORIGINS=http://127.0.0.1:8765,http://localhost:8765
if not exist .venv (
  py -3.11 -m venv .venv
  if errorlevel 1 py -3 -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist output mkdir output
python app.py
pause
