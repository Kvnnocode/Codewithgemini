# backend/app/config.py
from __future__ import annotations

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# Lade Umgebungsvariablen aus einer .env-Datei, falls vorhanden
load_dotenv()

# --- LOGGING KONFIGURATION ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# --- OPENAI EINSTELLUNGEN ---
# Der API Key sollte niemals fest im Code stehen
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

# --- GENERIERUNGS-PARAMETER ---
# Maximale Zeichenanzahl für den Sales-Pitch im Header
# FIX: Reduziert auf 450 Zeichen, um Überlauf in der PPTX-Textbox zu vermeiden
HEADER_MAX_CHARS = int(os.getenv("HEADER_MAX_CHARS", "450"))

# Anzahl der Zeilen aus dem Langprofil, die als Kontext an die KI gesendet werden
MAX_LANGPROFIL_EVIDENCE = 120

# --- PFAD-EINSTELLUNGEN ---
APP_DIR = Path(__file__).parent
BASE_DIR = APP_DIR.parent

# Verzeichnisse für temporäre Daten
TEMP_DIR = BASE_DIR / "temp"
TEMP_DIR.mkdir(exist_ok=True)

# Überprüfung der kritischen Einstellungen
if not OPENAI_API_KEY:
    logging.getLogger("Config").warning("WARNUNG: OPENAI_API_KEY ist nicht gesetzt. KI-Funktionen werden fehlschlagen.")