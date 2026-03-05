# backend/app/setcard_model.py
from __future__ import annotations

import logging
from typing import Dict, List, Any, Tuple

# Logger für die Analyse der PPTX-Inhalte
logger = logging.getLogger("SetcardModel")

def build_structured_setcard(profile_blocks: Dict[str, str]) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, dict]]:
    """
    Analysiert die PPTX-Blöcke und erstellt ein Modell mit festen ID-Namensräumen.
    Das ist der 'Vertrag' für die KI.
    """
    items = []
    index = {}
    meta = {}

    # 1. Der Header (Fixe ID: header.summary)
    summary_text = profile_blocks.get("summary", "").strip()
    if summary_text:
        sid = "header.summary"
        items.append({"id": sid, "text": summary_text, "context": "Narrative Zusammenfassung"})
        index[sid] = summary_text
        meta[sid] = {"block": "summary"}

    # 2. Die Skills (Namensraum: skills.[kategorie].[index])
    skill_text = profile_blocks.get("skills", "")
    if skill_text:
        current_cat = "branche"
        # Wir setzen die Zähler pro Kategorie zurück, damit die KI bei 0 anfangen kann
        counters = {"branche": 0, "fachlich": 0, "technisch": 0, "allgemein": 0}
        
        for line in skill_text.splitlines():
            ln = line.strip()
            if not ln: continue
            
            clean = ln.lower().replace(":", "").replace("-", "").strip()
            if any(h in clean for h in ["branchen", "branche"]): current_cat = "branche"
            elif any(h in clean for h in ["fachliche", "fachlich"]): current_cat = "fachlich"
            elif any(h in clean for h in ["technische", "technisch", "it"]): current_cat = "technisch"
            else:
                val = ln.lstrip("- •>").strip()
                if val:
                    count = counters[current_cat]
                    sid = f"skills.{current_cat}.{count}"
                    items.append({"id": sid, "text": val, "category": current_cat})
                    index[sid] = val
                    meta[sid] = {"block": "skills", "heading": current_cat, "pos": count}
                    counters[current_cat] += 1

    # 3. Projekte (Namensraum: achievements_N.index)
    for n in range(1, 4):
        block = f"achievements_{n}"
        text = profile_blocks.get(block, "")
        if text:
            for i, line in enumerate(text.splitlines()):
                ln = line.strip().lstrip("- •>").strip()
                if ln:
                    sid = f"{block}.{i}"
                    items.append({"id": sid, "text": ln})
                    index[sid] = ln
                    meta[sid] = {"block": block, "pos": i}

    return {"items": items}, index, meta