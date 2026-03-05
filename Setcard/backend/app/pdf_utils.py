# backend/app/pdf_utils.py
from __future__ import annotations

import logging
from typing import Optional
from pypdf import PdfReader

# Logger für die PDF-Verarbeitung initialisieren
logger = logging.getLogger("PDFUtils")

def extract_pdf_text(pdf_path: str) -> str:
    """
    Extrahiert den gesamten Text aus einer PDF-Datei (Ausschreibung).
    Nutzt pypdf für eine robuste und schnelle Extraktion.
    """
    try:
        if not pdf_path:
            logger.warning("Kein PDF-Pfad angegeben.")
            return ""
            
        # PDF-Datei einlesen
        reader = PdfReader(pdf_path)
        text_parts = []
        
        # Alle Seiten durchlaufen und Text extrahieren
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
                
        # Text zusammenfügen
        full_text = "\n".join(text_parts)
        
        # Bereinigung: Entferne übermäßige Leerzeichen und normalisiere Zeilenumbrüche
        # Dies hilft der KI, den Kontext ohne 'Rauschen' zu verstehen
        full_text = " ".join(full_text.split())
        
        logger.info(f"PDF erfolgreich extrahiert: {len(full_text)} Zeichen gefunden.")
        return full_text
        
    except Exception as e:
        logger.error(f"Fehler bei der PDF-Extraktion von {pdf_path}: {e}")
        return ""

def get_page_count(pdf_path: str) -> int:
    """Gibt die Anzahl der Seiten in der PDF zurück."""
    try:
        reader = PdfReader(pdf_path)
        return len(reader.pages)
    except:
        return 0