# backend/app/job_quote_extractor.py
from __future__ import annotations

import logging
import re
from typing import List

# Logger für die Analyse der Anforderungen initialisieren
logger = logging.getLogger("JobQuoteExtractor")

def extract_job_quotes(job_text: str) -> List[str]:
    """
    Extrahiert prägnante Kernanforderungen (Zitate) aus dem Ausschreibungstext.
    Diese helfen der KI, den spezifischen Fokus des Kunden (z. B. Methodik oder Tech-Stack) 
    besser zu erfassen und im Rephrasing zu spiegeln.
    """
    if not job_text:
        return []

    # Text in Sätze zerlegen (Heuristik basierend auf Satzzeichen)
    # Wir suchen nach typischen Satzenden gefolgt von Leerzeichen
    sentences = re.split(r'(?<=[.!?])\s+', job_text)
    
    quotes = []
    
    # Schlüsselwörter, die oft Anforderungen oder Verantwortlichkeiten einleiten
    target_keywords = [
        "verantwortlich", "aufgaben", "kenntnisse", "erfahrung", 
        "profil", "qualifikation", "stack", "beherrschen",
        "umsetzung", "begleitung", "design", "architektur",
        "erwartet", "voraussetzung", "fokus"
    ]

    for sentence in sentences:
        s_clean = sentence.strip()
        
        # Filter-Kriterien für qualitativ hochwertige Zitate:
        # 1. Länge zwischen 40 und 250 Zeichen (vermeidet Fragmente oder ganze Absätze)
        # 2. Enthält eines der Ziel-Keywords
        if 40 < len(s_clean) < 250:
            if any(kw in s_clean.lower() for kw in target_keywords):
                # Bereinigung von überflüssigen Zeilenumbrüchen innerhalb des Satzes
                s_clean = re.sub(r'\s+', ' ', s_clean)
                quotes.append(s_clean)

    # Wir limitieren das Ergebnis auf die 15 relevantesten Treffer, 
    # um den Kontext für die KI kompakt zu halten.
    final_quotes = quotes[:15]
    
    logger.info(f"Extraktion abgeschlossen: {len(final_quotes)} relevante Job-Zitate identifiziert.")
    return final_quotes