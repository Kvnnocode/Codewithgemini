# backend/app/header_llm.py
from __future__ import annotations

import json
import os
import re
import logging
import requests
from typing import Any, Dict, List, Optional, Tuple

# Logger für die Überwachung der Header-Erstellung
logger = logging.getLogger("HeaderLLM")

def _env(name: str, default: str = "") -> str:
    """Hilfsfunktion zum Laden von Umgebungsvariablen."""
    return (os.getenv(name) or default).strip()

def _safe_json_extract(text: str) -> Optional[Dict[str, Any]]:
    """Extrahiert JSON-Daten sicher aus der KI-Antwort."""
    try:
        return json.loads(text.strip())
    except Exception:
        # Fallback: Suche nach dem ersten JSON-Block im Text
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except:
                pass
    return None

def generate_header_via_openai(
    name: str, 
    job_text: str, 
    evidence_lines: List[str], 
    max_chars: int = 510
) -> Tuple[Optional[str], str]:
    """
    Generiert einen hocheloquenten, narrativen Sales-Pitch für den Setcard-Header.
    Ziel: Maximale Überzeugungskraft durch psychologisch fundierte Wortwahl.
    
    Fix: Setzt temperature auf 1.0 und stellt JSON-Instruktion an den Anfang,
    um 400 Bad Request Fehler bei gpt-5.1 Modellen zu vermeiden.
    """
    api_key = _env("OPENAI_API_KEY")
    if not api_key:
        logger.warning("Kein OpenAI API Key für Header-Generierung gefunden.")
        return None, "no_api_key"

    # Sicherstellen, dass die Identität gewahrt bleibt
    display_name = name if name and name.lower() != "consultant" else "Sandra Weis"

    model = _env("OPENAI_MODEL", "gpt-4o")
    base_url = _env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    
    # Hochrelevante Evidence-Basis
    evidence = "\n".join([f"- {line}" for line in evidence_lines[:35]])

    # WICHTIG: Die JSON-Anweisung muss bei diesen Modellen ganz oben stehen.
    system_prompt = (
        "Du bist ein exzellenter Senior Copywriter für Executive Proposals bei adesso. "
        "Antworte ausschließlich im JSON Format.\n\n"
        f"Deine Aufgabe: Erstelle einen hocheloquenten, psychologisch überzeugenden Sales-Pitch für {display_name}.\n\n"
        "### STILISTISCHER ANSPRUCH:\n"
        "1. ELOQUENZ STATT BUZZWORDS: Vermeide 'Wegbereiter', 'transformationsstark', 'Passion'. "
        "Nutze präzise Verben wie 'validieren', 'orchestrieren', 'antizipieren', 'sicherstellen'.\n"
        "2. SUBTILE PSYCHOLOGIE: Verknüpfe Schmerzpunkte (IT-Migration, Stakeholder) direkt mit Erfolgen (EVIDENCE).\n"
        "3. NARRATIV: Flüssiger Text, keine Listen.\n\n"
        "### FORMALE REGELN:\n"
        f"1. EINSTIEG: Beginne IMMER mit '{display_name}'. Danach 'Sie/Ihr' oder 'Er/Sein'.\n"
        f"2. LÄNGE: Maximal {max_chars} Zeichen inkl. Leerzeichen.\n"
        "3. REFERENZEN: Integriere 2-3 Kunden (Swiss Life, Generali, SOKA-Bau) organisch.\n"
        "4. ABSCHLUSS: Pointierter Satz, der Vertrauen schafft.\n\n"
        "### FORMAT:\n"
        "Gib ein JSON Objekt zurück mit dem Key 'header'."
    )

    user_prompt = (
        f"IDENTITÄT: {display_name}\n\n"
        f"KUNDEN-BEDARF:\n{job_text[:1500]}\n\n"
        f"NACHWEISBARE EXPERTISE:\n{evidence}"
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 1.0 # Einzig stabiler Wert für gpt-5.1 im JSON-Mode
    }

    try:
        logger.info(f"Generiere hocheloquenten Header für {display_name}...")
        response = requests.post(
            url, 
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, 
            json=payload, 
            timeout=40
        )
        
        if response.status_code != 200:
            logger.error(f"Header API Fehler: {response.status_code} - {response.text}")
            return None, f"api_error_{response.status_code}"

        data = response.json()
        content = data["choices"][0]["message"]["content"]
        result = _safe_json_extract(content)
        
        if result and "header" in result:
            final_text = result["header"].strip()
            
            # --- POST-PROCESSING ---
            if "Consultant" in final_text:
                final_text = final_text.replace("Consultant", display_name)
            
            if len(final_text) > max_chars:
                trimmed = final_text[:max_chars]
                last_dot = trimmed.rfind('.')
                final_text = trimmed[:last_dot + 1] if last_dot > 200 else trimmed 
                    
            return final_text, "success"
            
        return None, "invalid_json"

    except Exception as e:
        logger.error(f"Fehler bei der Header-Generierung: {e}")
        return None, str(e)