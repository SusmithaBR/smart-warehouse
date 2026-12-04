"""
Entry point for Vercel. Vercel looks for a Flask object called `app` in this file.

Vercel's file system is read-only except /tmp, so without DATABASE_URL the SQLite
database and AI settings live in /tmp. That data is temporary: each new server
instance starts again from the sample data (loaded automatically on first request).
Set DATABASE_URL in the Vercel project settings to keep data permanently.
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "backend"))

if not os.getenv("DATABASE_URL"):
    os.environ.setdefault("SQLITE_PATH", "/tmp/warehouse.db")
os.environ.setdefault("AI_SETTINGS_PATH", "/tmp/ai_settings.json")

from app import app  # noqa: E402,F401
