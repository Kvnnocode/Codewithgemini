# backend/app/skills_processor.py
from __future__ import annotations

import logging
from typing import Dict, List

# Logger für die Formatierungs-Logik
logger = logging.getLogger("SkillsProcessor")

# Zentrale Definition der adesso-Überschriften
# Diese müssen exakt mit den Kategorien im setcard_model übereinstimmen
SKILL_HEADINGS = {
    "branche": "Branchenkenntnisse",
    "fachlich": "Fachliche Kompetenz",
    "technisch": "Technische Kompetenz"
}

def build_skills_block(current_state: Dict[str, str], setcard_meta: Dict[str, dict]) -> str:
    """
    Erstellt den Textblock für die Kernkompetenzen mit strikter Formatierung.
    
    Regeln:
    - Überschriften (z.B. Branchenkenntnisse) stehen ohne Präfix.
    - Alle Kompetenz-Einträge erhalten das Präfix "> ".
    - Zwischen den Kategorien wird eine Leerzeile für den vertikalen Abstand eingefügt.
    - Die Reihenfolge innerhalb einer Kategorie folgt der Priorisierung durch die KI.
    """
    final_lines = []
    
    for cat_key, cat_label in SKILL_HEADINGS.items():
        # Sammle alle IDs, die zu dieser Kategorie gehören (z.B. skills.branche.0, .1, ...)
        cat_ids = [
            k for k, v in setcard_meta.items() 
            if v.get("block") == "skills" and v.get("heading") == cat_key
        ]
        
        # Numerische Sortierung der IDs sicherstellen (0, 1, 2...)
        # Da der Planner die wichtigste Info in die niedrigste ID schreibt, 
        # bleibt die Relevanz-Sortierung hier erhalten.
        cat_ids.sort(key=lambda x: int(x.split(".")[-1]) if x.split(".")[-1].isdigit() else 999)
        
        # Texte aus dem aktuellen Status (inkl. KI-Optimierung) abrufen
        items = [current_state[cid] for cid in cat_ids if cid in current_state]
        
        if items:
            # Optischer Abstand (Leerzeile) zum vorherigen Block
            if final_lines:
                final_lines.append("")
            
            # 1. Die Kategorie-Überschrift (Ohne Präfix für die Schablonen-Erkennung)
            final_lines.append(cat_label)
            
            # 2. Die einzelnen Skills (Mit "> " Präfix)
            for item in items:
                # Bereinigung: Falls die KI bereits ein Präfix mitgeliefert hat, entfernen wir es
                clean_item = item.strip().lstrip("- •>").strip()
                if clean_item:
                    # Einheitliche Formatierung mit "> "
                    final_lines.append(f"> {clean_item}")
                    
    logger.debug(f"Skills-Block mit {len(final_lines)} Zeilen generiert.")
    return "\n".join(final_lines)