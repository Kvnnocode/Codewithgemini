# backend/app/transform_applier.py
from __future__ import annotations

import logging
from typing import Any, Dict, List

# Import der Formatierungs-Logik für die Kompetenzen
from . import skills_processor

# Logger für die Anwendung der Transformationen
logger = logging.getLogger("TransformApplier")

def apply_transform_plan(
    profile_blocks: Dict[str, str],
    validated_plan: Dict[str, Any],
    setcard_index: Dict[str, str],
    setcard_meta: Dict[str, dict]
) -> Dict[str, str]:
    """
    Wendet den validierten Plan an und baut die Textblöcke für die PPTX neu zusammen.
    
    Besonderheiten:
    1. Header: Verarbeitet den narrativen Sales-Pitch (header.summary).
    2. Skills: Der skills_processor wird IMMER aufgerufen, um das Design ("> " Präfixe) 
       und die Abstände zu garantieren, auch wenn inhaltlich nichts geändert wurde.
    3. Projekte: Rekonstruiert die Achievements aus den Einzel-IDs.
    """
    # Basis: Die ursprünglichen Texte aus der PPTX
    out_blocks = dict(profile_blocks)
    
    # Arbeitskopie des Inhalts-Status (ID -> Text)
    current_state = setcard_index.copy()
    
    ops = validated_plan.get("operations", [])
    
    # 1. Validierte Transformationen (KI-Optimierungen) in den Status einpflegen
    if ops:
        for op in ops:
            op_type = op.get("op")
            target_ids = op.get("from_ids", [])
            new_text = op.get("to_text")
            
            if op_type == "rephrase" and new_text and target_ids:
                # Die primäre ID übernimmt den neuen (narrativen) Text
                primary_id = target_ids[0]
                current_state[primary_id] = new_text
                # Falls mehrere Zeilen zu einer zusammengefasst wurden, die restlichen entfernen
                for other in target_ids[1:]:
                    if other in current_state:
                        del current_state[other]
                            
            elif op_type == "remove":
                for tid in target_ids:
                    if tid in current_state:
                        del current_state[tid]
    else:
        logger.info("Keine validen Operationen gefunden - Formatierung wird auf das Original angewendet.")

    # 2. Rekonstruktion der PPTX-Blöcke aus dem aktuellen Status
    
    # --- A) Zusammenfassung (Header / Summary) ---
    # Hier landet der hochwertige narrative Pitch für Sandra Weis
    if "header.summary" in current_state:
        out_blocks["summary"] = current_state["header.summary"]

    # --- B) Erfolge und Aufgaben (Achievements 1-3) ---
    for n in range(1, 4):
        key = f"achievements_{n}"
        if key in profile_blocks:
            # Sammle alle IDs, die zu diesem spezifischen Projekt-Block gehören
            block_ids = [k for k, v in setcard_meta.items() if v.get("block") == key]
            # Numerische Sortierung der IDs (.0, .1, .2) für die richtige Reihenfolge
            block_ids.sort(key=lambda x: int(x.split(".")[-1]) if x.split(".")[-1].isdigit() else 999)
            
            lines = [current_state[bid] for bid in block_ids if bid in current_state]
            out_blocks[key] = "\n".join(lines) if lines else ""

    # --- C) Kernkompetenzen (Skills) ---
    # WICHTIG: Wir rufen den Prozessor IMMER auf.
    # Er sorgt für die "> " Präfixe, die Fett-Logik der Überschriften und die Abstände.
    if "skills" in profile_blocks:
        out_blocks["skills"] = skills_processor.build_skills_block(
            current_state, 
            setcard_meta
        )

    logger.info("Transformationen erfolgreich auf das Modell angewendet.")
    return out_blocks