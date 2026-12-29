@echo off
title MEDBAY - Python Flask
cd /d "%~dp0"
echo Starting MEDBAY...
if not exist ".venv" (
  echo Creating Python virtual environment...
  py -m venv .venv
)
call .venv\Scripts\activate
echo Installing required packages...
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Open your browser at http://127.0.0.1:5000
echo Keep this window open while using MEDBAY.
python app.py
pause
