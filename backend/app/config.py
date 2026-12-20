"""Paths and settings, read from backend/.env."""

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
DATA_DIR = ROOT / "takehome-A-data"

load_dotenv(BACKEND / ".env")

MODEL = os.getenv("MODEL", "gpt-4.1-mini")
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2")
