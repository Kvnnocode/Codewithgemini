# backend/app/align.py
from __future__ import annotations

import logging
import os
from typing import Dict, List, Set

# Import der spezialisierten Logik-Module
from . import offline_aligner
from . import header_llm
from . import skills_processor
from . import setcard_model

# Logger für die Überwachung der Ausrichtungs-Strategie
logger = logging.getLogger("AlignmentOrchestrator")

def generate_replacements(profile_blocks: Dict[str, str], job_text: str) -> Dict[str, str]:
    """
    Diese Funktion ist die Steuerzentrale für das 'Standard-Alignment'.
    Sie kommt zum Einsatz, wenn der komplexe KI-Planner (transform_planner) 
    fehlschlägt oder deaktiviert ist.
    
    Strategie:
    1. Header/Summary: Falls ein API-Key da ist, wird ein smarter Sales-Pitch generiert.
    2. Kernkompetenzen: Nutzt den skills_processor für das "> " Design und korrekte Abstände.
    3. Erfolge & Projekte: Diese werden rein deterministisch nach Relevanz sortiert.
    """
    logger.info("Starte Alignment-Orchestrierung (Deterministisch + Smart Header)...")
    
    # 1. Vorbereitung: Job-Keywords extrahieren
    try:
        _, kw_set = offline_aligner.extract_job_terms(job_text)
        logger.debug(f"Matching-Basis: Keywords für Scoring identifiziert.")
    except Exception as e:
        logger.error(f"Fehler bei der Keyword-Analyse: {e}")
        return profile_blocks

    # 2. Modellierung der Setcard (erforderlich für den skills_processor)
    # Wir zerlegen die Blöcke in ein ID-basiertes Modell
    _, setcard_index, setcard_meta = setcard_model.build_structured_setcard(profile_blocks)

    replacements: Dict[str, str] = {}
    current_state = setcard_index.copy()

    # 3. Block-für-Block Verarbeitung
    for key, original_text in profile_blocks.items():
        if not original_text:
            replacements[key] = ""
            continue

        try:
            # --- FALL A: Der Header (Zusammenfassung) ---
            if key == "summary":
                api_key = os.getenv("OPENAI_API_KEY")
                if api_key and api_key.strip():
                    logger.info("Versuche smarten Header via LLM im Fallback-Modus...")
                    evidence = offline_aligner._pick_header_evidence_lines(profile_blocks, job_text)
                    
                    header_text, _ = header_llm.generate_header_via_openai(
                        name="Consultant",
                        job_text=job_text,
                        evidence_lines=evidence
                    )
                    
                    if header_text:
                        replacements[key] = header_text
                        continue
                
                replacements[key] = original_text

            # --- FALL B: Die Kernkompetenzen (Skills) ---
            elif key == "skills":
                # Der skills_processor kümmert sich um "> " Präfixe, Header-Fettung
                # und die sauberen Leerzeilen zwischen Branchen/Fachlich/Technisch.
                replacements[key] = skills_processor.build_skills_block(
                    current_state, 
                    setcard_meta
                )

            # --- FALL C: Projektdetails & Erfolge ---
            elif key.startswith("achievements"):
                # Hier nutzen wir das deterministische Reordering von offline_aligner
                replacements[key] = offline_aligner.align_achievements(original_text, kw_set)

            # --- FALL D: Alles andere ---
            else:
                replacements[key] = original_text.strip()

        except Exception as e:
            logger.warning(f"Fehler beim Alignment des Blocks '{key}': {e}")
            replacements[key] = original_text

    logger.info(f"Alignment abgeschlossen. {len(replacements)} Blöcke für Rendering vorbereitet.")
    return replacements