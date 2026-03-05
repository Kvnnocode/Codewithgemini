# backend/app/langprofil_parser.py
from __future__ import annotations

import logging
import re
from typing import List, Set

from docx import Document

# Logger für die Dokumentenverarbeitung
logger = logging.getLogger("LangprofilParser")

def parse_langprofil_evidence(docx_path: str) -> List[str]:
    """
    Extrahiert alle Textzeilen aus einem Word-Dokument (Langprofil).
    Diese dienen als Rohmaterial für die KI-Beweisführung im Planner.
    """
    try:
        if not docx_path:
            return []
            
        doc = Document(docx_path)
        lines = []
        
        # Absätze auslesen
        for para in doc.paragraphs:
            text = para.text.strip()
            # Wir ignorieren sehr kurze Zeilen oder reine Seitenzahlen
            if len(text) > 10:
                # Bereinigung von doppelten Leerzeichen
                text = re.sub(r'\s+', ' ', text)
                lines.append(text)
                
        # Tabelleninhalte extrahieren (Projekte sind oft in Tabellen strukturiert)
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                if len(row_text) > 10:
                    lines.append(row_text)

        logger.info(f"Langprofil erfolgreich eingelesen: {len(lines)} Textsegmente extrahiert.")
        return lines
        
    except Exception as e:
        logger.error(f"Fehler beim Parsen des Langprofils: {e}")
        return []

def pick_top_evidence(evidence_lines: List[str], job_terms: List[str], limit: int = 100) -> List[str]:
    """
    Selektiert die relevantesten Zeilen aus dem Langprofil basierend auf Keyword-Matching.
    Dies reduziert das Rauschen für die KI und spart Tokens.
    """
    if not evidence_lines or not job_terms:
        return evidence_lines[:limit]

    # Suchbegriffe für den Abgleich vorbereiten
    terms_set = {t.lower() for t in job_terms}
    
    scored_lines = []
    for line in evidence_lines:
        # Score berechnen: Anzahl der Übereinstimmungen mit Job-Keywords
        words = set(re.findall(r'\w+', line.lower()))
        score = len(words.intersection(terms_set))
        
        # Wir nehmen nur Zeilen mit mindestens einem Treffer auf
        if score > 0:
            scored_lines.append((score, line))

    # Sortieren nach Relevanz-Score (höchster zuerst)
    scored_lines.sort(key=lambda x: x[0], reverse=True)
    
    # Rückgabe der besten Treffer bis zum Limit
    return [line for score, line in scored_lines[:limit]]