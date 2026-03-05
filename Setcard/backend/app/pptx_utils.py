# backend/app/pptx_utils.py
from __future__ import annotations

import copy
import logging
from typing import Dict, Optional, Any
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Pt

# Logger für Fehlerdiagnose
logger = logging.getLogger(__name__)

# Bekannte Begriffe, die als Überschriften erkannt werden, um sie fett zu lassen
ADESSO_HEADINGS = [
    "Branchenkenntnisse", 
    "Fachliche Kompetenz", 
    "Technische Kompetenz",
    "Rolle:",
    "Ausbildung",
    "Zertifikate"
]

# Mapping der Shape-Namen aus der adesso-Vorlage
TEMPLATE_SHAPE_MAP: Dict[str, str] = {
    "summary": "description_%1000",
    "skills": "competence_%300",
    "education": "education_%300",
    "certificates": "certificates_%300",
    "projects_1": "project_roles_1_%200",
    "projects_2": "project_roles_2_%200",
    "projects_3": "project_roles_3_%200",
    "achievements_1": "project_tasks_1_%700",
    "achievements_2": "project_tasks_2_%700",
    "achievements_3": "project_tasks_3_%700",
}

def load_presentation(f) -> Presentation:
    """Lädt die PowerPoint-Präsentation aus einem File-Like Object."""
    return Presentation(f)

def find_key_shapes(prs: Presentation) -> Dict[str, Any]:
    """Sucht auf der ersten Folie nach den Textboxen anhand der Platzhalternamen."""
    found = {}
    if not prs.slides: return found
    slide = prs.slides[0]
    for shape in slide.shapes:
        name = shape.name or ""
        for key, pattern in TEMPLATE_SHAPE_MAP.items():
            if pattern in name:
                found[key] = (0, shape.shape_id)
    return found

def _get_shape_by_ref(prs: Presentation, ref: tuple) -> Any:
    """Findet ein Shape-Objekt über Slide-Index und Shape-ID."""
    slide_idx, shape_id = ref
    try:
        slide = prs.slides[slide_idx]
        for shape in slide.shapes:
            if shape.shape_id == shape_id:
                return shape
    except Exception: pass
    return None

def get_shape_text(prs: Presentation, ref: tuple) -> str:
    """Liest den aktuellen Text einer Box aus."""
    shape = _get_shape_by_ref(prs, ref)
    return shape.text_frame.text if shape and shape.has_text_frame else ""

def _clone_paragraph_perfect(parent_tf, template_p, text, force_pt: Optional[int] = None):
    """
    Erzeugt einen neuen Absatz durch direktes Klonen des XML-Elements.
    Passt Fett-Status und optional die Schriftgröße an.
    """
    try:
        # 1. XML-Element des Templates tiefenkopieren
        new_p_xml = copy.deepcopy(template_p._p)
        
        # 2. In das TextFrame der Zielbox einfügen
        parent_tf._txBody.append(new_p_xml)
        
        # 3. Den neuen Absatz als Objekt greifen
        new_p = parent_tf.paragraphs[-1]
        
        # Prüfung: Ist es eine Überschrift?
        is_heading = any(h in text for h in ADESSO_HEADINGS) or text.endswith(":")
        
        # 4. Den Text im geklonten Run ersetzen
        if new_p.runs:
            run = new_p.runs[0]
            run.text = text
            # Formatierung steuern
            run.font.bold = True if is_heading else False
            if force_pt:
                run.font.size = Pt(force_pt)
                
            for r in new_p.runs[1:]:
                r.text = ""
        else:
            run = new_p.add_run()
            run.text = text
            run.font.bold = True if is_heading else False
            if force_pt:
                run.font.size = Pt(force_pt)
        
        return new_p
    except Exception as e:
        logger.error(f"Fehler beim XML-Klonen: {e}")
        return None

def replace_text_style_safe(prs: Presentation, ref: tuple, new_text: str):
    """
    Ersetzt Text in einer Box mit der 'Gussform-Methode'.
    Erzwingt PT9 für den Header (Summary/Description).
    """
    shape = _get_shape_by_ref(prs, ref)
    if not shape or not shape.has_text_frame: return

    # Check: Ist dies die Summary-Box?
    force_pt = None
    if shape.name and "description_%1000" in shape.name:
        force_pt = 9

    tf = shape.text_frame
    lines = new_text.splitlines()
    if not lines:
        tf.text = ""
        return

    # Schablone suchen
    template_p = None
    for p in tf.paragraphs:
        if p.text.strip():
            template_p = p
            break
    
    if not template_p:
        template_p = tf.paragraphs[0]
    
    # Alte Absätze entfernen
    p_elements = [p._p for p in tf.paragraphs]
    for p_el in p_elements:
        p_el.getparent().remove(p_el)

    # Neue Absätze 'gießen'
    for line in lines:
        _clone_paragraph_perfect(tf, template_p, line, force_pt=force_pt)

    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE

def set_shape_text(prs, ref, text):
    """Alias für die sichere Textersetzung."""
    replace_text_style_safe(prs, ref, text)