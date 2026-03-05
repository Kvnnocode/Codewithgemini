from __future__ import annotations

import json
import os
import requests
from typing import Any, Dict, List, Optional

# Standard-Einstellungen für die OpenAI API
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o"

def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    """Lädt Umgebungsvariablen sicher aus dem System."""
    v = os.getenv(name)
    return v.strip() if v else default

def _headers(api_key: str) -> Dict[str, str]:
    """Erstellt die notwendigen HTTP-Header für die API-Anfrage."""
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

def generate_replacements_via_openai(profile_blocks: Dict[str, str], job_text: str) -> Optional[Dict[str, str]]:
    """
    Führt einen direkten KI-Call aus, um Texte umzuformulieren.
    Diese Funktion wird als robuster Fallback genutzt, falls der 
    Transform-Planner fehlschlägt oder ein schnelles Rephrasing ohne
    komplexe Validierung gewünscht ist.
    """
    api_key = _env("OPENAI_API_KEY")
    if not api_key:
        print("DEBUG: Kein API Key gefunden.")
        return None

    model = _env("OPENAI_MODEL", DEFAULT_MODEL)
    # Nutzt die konfigurierte Basis-URL (wichtig für Proxy-Setups)
    url = f"{_env('OPENAI_BASE_URL', DEFAULT_BASE_URL).rstrip('/')}/chat/completions"

    # Definition der KI-Rolle und der strikten Schreibregeln
    system_prompt = (
        "Du bist ein Senior Proposal Writer für IT-Consulting. "
        "Deine Aufgabe: Schreibe die Profil-Blöcke (Skills, Zusammenfassung) um, "
        "damit sie perfekt auf die Jobbeschreibung passen.\n"
        "REGELN:\n"
        "1. Nutze das Wording des Kunden (aus der Jobbeschreibung).\n"
        "2. Erfinde keine Fakten, aber interpretiere bestehende Skills vorteilhaft.\n"
        "3. Die Ausgabe muss ein valides JSON-Objekt sein: {\"replacements\": [{\"key\": \"...\", \"text\": \"...\"}]}"
    )

    user_prompt = f"""
    JOB DESCRIPTION (Kundenbedarf):
    {job_text[:4000]}
    
    AKTUELLE PROFIL-BLÖCKE (Source A):
    {json.dumps(profile_blocks, ensure_ascii=False)}
    """

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.3 # Niedrig für hohe Konsistenz der Fakten
    }

    try:
        # API-Anfrage absenden
        resp = requests.post(url, headers=_headers(api_key), json=payload, timeout=60)
        resp.raise_for_status()
        
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        
        # Umwandlung der Liste in ein einfaches Dictionary für die Anwendung
        replacements = {}
        for item in parsed.get("replacements", []):
            if "key" in item and "text" in item:
                replacements[item["key"]] = item["text"]
        
        return replacements

    except Exception as e:
        print(f"OpenAI Client Error: {e}")
        return None