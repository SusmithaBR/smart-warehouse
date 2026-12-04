#!/usr/bin/env bash
# macOS / Linux: install requirements and start the website on http://localhost:5000
cd "$(dirname "$0")/backend"
python3 -m pip install -r requirements.txt
python3 app.py
