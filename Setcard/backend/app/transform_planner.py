# backend/app/transform_planner.py
from __future__ import annotations

import json
import os
import requests
import logging
from typing import Any, Dict, List, Optional

# Logger für die Überwachung der KI-Planung
logger = logging.getLogger("TransformPlanner")

# Standard-Konfiguration
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o"

def _env(n: str, d: Optional[str] = None) -> str:
    """Hilfsfunktion zum sicheren Laden von Umgebungsvariablen."""
    v = os.getenv(n)
    return d if v is None or not str(v).strip() else str(v).strip()

def generate_transform_plan(
    setcard: Dict[str, Any],
    job: Dict[str, Any],
    targets: List[str],
    langprofil_evidence: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Erstellt den strategischen Umformulierungsplan für die Setcard.
    
    Fokus:
    - Verpflichtende ID-Treue zur Vermeidung von Validierungsfehlern.
    - Narrative Header-Gestaltung in der 3. Person (Sandra Weis Stil).
    - Radikale Kürzung der Branchenkenntnisse auf 1-2 Begriffe.
    """
    key = _env("OPENAI_API_KEY")
    if not key:
        logger.error("Kein OpenAI API Key konfiguriert.")
        raise RuntimeError("OPENAI_API_KEY fehlt.")
    
    model = _env("OPENAI_MODEL", DEFAULT_MODEL)
    base_url = _env("OPENAI_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    url = f"{base_url}/chat/completions"

    # Whitelist der erlaubten IDs direkt aus dem Modell ziehen
    valid_ids = [item["id"] for item in setcard.get("items", [])]

    system_prompt = (
        "Du bist ein Senior Proposal Writer für IT-Consulting.\n"
        "Deine Aufgabe: Erstelle einen Optimierungsplan (JSON) für eine Setcard.\n\n"
        "### STRIKTE REGEL FÜR IDs:\n"
        f"Nutze NUR IDs aus dieser Liste: {', '.join(valid_ids)}\n"
        "Ändere keine Punkte oder Bezeichnungen der IDs. Erfinde KEINE neuen IDs.\n\n"
        "### REGELN FÜR DEN HEADER (header.summary):\n"
        "Schreibe einen flüssigen, narrativen Sales-Pitch in der 3. Person.\n"
        "Beispiel: 'Sandra Weis ist eine erfahrene Change-Managerin mit tiefem Versicherungs-Know-how... "
        "Durch ihre Erfahrung bei [Kunden] stellt sie sicher, dass...'\n\n"
        "### REGELN FÜR KERNKOMPETENZEN (skills.*):\n"
        "Branchenkenntnisse müssen EXTREM PRÄGNANT sein (1-2 Wörter).\n"
        "Sortiere die wichtigsten Treffer für den Kunden nach oben (niedrigste IDs zuerst).\n\n"
        "Antworte IMMER im JSON-Format."
    )
    
    user_prompt = f"""
    JOB-BEDARF (Quelle A):
    {json.dumps(job.get("text", "")[:2500], ensure_ascii=False)}
    
    FAKTENBASIS LANGPROFIL (Quelle B):
    {json.dumps(langprofil_evidence[:100] if langprofil_evidence else [], ensure_ascii=False)}
    
    IST-ZUSTAND SETCARD-ITEMS (IDs beachten!):
    {json.dumps(setcard.get("items", []), ensure_ascii=False)}
    """

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.0, # KRITISCH: Verhindert das Erfinden von IDs
        "response_format": { "type": "json_object" }
    }

    try:
        logger.info(f"KI-Planung startet mit Modell: {model} (Temperature: 0.0)...")
        r = requests.post(
            url, 
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, 
            json=payload, 
            timeout=90
        )
        r.raise_for_status()
        
        raw_content = r.json()["choices"][0]["message"]["content"]
        return json.loads(raw_content)
        
    except Exception as e:
        logger.error(f"Fehler in der KI-Planung: {e}")
        raise e