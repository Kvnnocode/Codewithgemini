# backend/app/transform_validator.py
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

# Logger für die Validierung der KI-Vorschläge
logger = logging.getLogger("TransformValidator")

def validate_transform_plan(
    plan: Dict[str, Any], 
    setcard_index: Dict[str, str], 
    langprofil_index: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Prüft, ob die von der KI vorgeschlagenen Operationen sicher und valide sind.
    
    Diese Komponente ist der entscheidende Filter:
    1. Sie stellt sicher, dass NUR IDs verwendet werden, die im aktuellen Modell existieren.
    2. Sie filtert ungültige oder leere Umformulierungen heraus.
    3. Sie protokolliert ID-Mismatches, um Fehler im Prompt-Engineering sichtbar zu machen.
    """
    if not isinstance(plan, dict) or "operations" not in plan:
        logger.warning("Validierung fehlgeschlagen: Ungültiges Plan-Format erhalten.")
        return {"operations": []}

    validated_ops = []
    ops = plan.get("operations", [])

    for op in ops:
        from_ids = op.get("from_ids", [])
        
        # Prüfung: Existieren die von der KI genannten IDs wirklich im aktuellen Modell?
        # Dies ist der kritische Check gegen Halluzinationen von IDs.
        valid_from_ids = []
        for fid in from_ids:
            if fid in setcard_index:
                valid_from_ids.append(fid)
            else:
                # DEBUG-LOG: Hier siehst du sofort im Terminal, wenn die KI IDs erfindet
                logger.warning(f"ID-ABGELEHNT: KI schlug '{fid}' vor, aber diese ID existiert nicht im Modell!")

        if not valid_from_ids:
            # Falls keine der IDs valide ist, überspringen wir die gesamte Operation
            continue

        op_type = op.get("op")
        to_text = op.get("to_text", "").strip()

        # Validierung basierend auf dem Operationstyp
        if op_type == "rephrase" and to_text:
            # Sicherheitscheck: KI neigt dazu, "..." zu senden, wenn sie keine Lust hat
            if len(to_text) < 5 or to_text.count(".") > 5:
                logger.debug(f"Operation übersprungen: Text sieht nach Platzhalter aus: '{to_text}'")
                continue
                
            validated_ops.append({
                "op": "rephrase",
                "from_ids": valid_from_ids,
                "to_text": to_text
            })
        elif op_type == "remove":
            validated_ops.append({
                "op": "remove",
                "from_ids": valid_from_ids
            })

    logger.info(f"Validierung abgeschlossen: {len(validated_ops)} von {len(ops)} Operationen sind valide.")
    return {"operations": validated_ops}