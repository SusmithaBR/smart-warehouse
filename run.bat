@echo off
REM Windows: double-click to install requirements and start the website
cd /d "%~dp0backend"
python -m pip install -r requirements.txt
start "" http://localhost:5000
python app.py
pause
