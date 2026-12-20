"""Paths and settings, read from the repo-root .env."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "takehome-A-data"

load_dotenv(ROOT / ".env")

MODEL = os.getenv("MODEL", "gpt-4.1-mini")
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2")
