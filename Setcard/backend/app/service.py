# backend/app/service.py
from __future__ import annotations

import os
import io
import logging
import tempfile
from typing import Optional, Dict, Any, List

from pptx import Presentation

# Import der Konfiguration und Hilfsmodule
from . import config
from . import pdf_utils
from . import pptx_utils
from . import job_quote_extractor
from . import offline_aligner
from . import setcard_model
from . import transform_planner
from . import transform_validator
from . import transform_applier
from . import langprofil_parser
from . import align

# Logger für die Prozessüberwachung
logger = logging.getLogger("SetcardService")

def generate_setcard(
    job_pdf_bytes: bytes,
    profile_pptx_bytes: bytes,
    langprofil_docx_bytes: Optional[bytes] = None
) -> bytes:
    """
    Hauptfunktion zur Generierung der Setcard.
    Kombiniert KI-basierte Inhaltsoptimierung mit striktem Layout-Erhalt.
    """
    
    # 1. Temporäre Dateien für die Verarbeitung erstellen
    t_job = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    t_job.write(job_pdf_bytes)
    t_job.close()
    
    t_docx = None
    if langprofil_docx_bytes:
        t_docx = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
        t_docx.write(langprofil_docx_bytes)
        t_docx.close()

    try:
        # --- ANALYSE-PHASE ---
        logger.info("Schritt 1: Analysiere Job-Ausschreibung...")
        job_text = pdf_utils.extract_pdf_text(t_job.name)
        job_terms_list, _ = offline_aligner.extract_job_terms(job_text)
        
        job_struct = {
            "text": job_text,
            "quotes": job_quote_extractor.extract_job_quotes(job_text),
            "terms": {t: 1 for t in job_terms_list}
        }

        logger.info("Schritt 2: Lade PPTX-Vorlage und analysiere Struktur...")
        prs = Presentation(io.BytesIO(profile_pptx_bytes))
        shape_refs = pptx_utils.find_key_shapes(prs)
        
        # Bestehende Texte aus den Boxen extrahieren
        profile_blocks = {}
        for key, ref in shape_refs.items():
            profile_blocks[key] = pptx_utils.get_shape_text(prs, ref)
            
        # Strukturiertes Modell für die KI erstellen (ID-Mapping)
        setcard_struct, setcard_index, setcard_meta = setcard_model.build_structured_setcard(profile_blocks)

        # Langprofil-Beweise (Evidence) sammeln
        lp_evidence = []
        lp_index = {}
        if t_docx:
            logger.info("Schritt 3: Suche relevante Fakten im Langprofil...")
            try:
                raw_lp_lines = langprofil_parser.parse_langprofil_evidence(t_docx.name)
                # Selektiere die 120 relevantesten Zeilen basierend auf den Job-Keywords
                top_evidence = langprofil_parser.pick_top_evidence(raw_lp_lines, job_terms_list, limit=120)
                for i, line in enumerate(top_evidence):
                    lid = f"lp.{i+1:03d}"
                    lp_evidence.append({"id": lid, "text": line})
                    lp_index[lid] = line
            except Exception as e:
                logger.error(f"Fehler bei Langprofil-Analyse: {e}")

        # --- KI-OPTIMIERUNG (SMART CONTENT) ---
        new_blocks = {}
        api_key = os.getenv("OPENAI_API_KEY")
        
        if api_key and api_key.strip():
            try:
                logger.info("Schritt 4: Starte KI-Matching (Transferleistung)...")
                targets = list(profile_blocks.keys())
                
                # Plan erstellen (Was soll wie umformuliert werden?)
                plan = transform_planner.generate_transform_plan(
                    setcard_struct,
                    job_struct,
                    targets=targets,
                    langprofil_evidence=lp_evidence
                )
                
                # Validierung gegen Halluzinationen
                val_result = transform_validator.validate_transform_plan(
                    plan, 
                    setcard_index, 
                    langprofil_index=lp_index
                )
                
                # Transformation anwenden
                new_blocks = transform_applier.apply_transform_plan(
                    profile_blocks,
                    val_result,
                    setcard_index,
                    setcard_meta
                )
                logger.info("KI-Optimierung erfolgreich.")
            except Exception as e:
                logger.error(f"KI-Prozess fehlgeschlagen: {e}")
                new_blocks = {} # Triggert Fallback
        
        # Fallback: Falls die KI nicht verfügbar ist, nutzen wir das einfache Alignment
        if not new_blocks:
            logger.info("Nutze Offline-Alignment (Fallback)...")
            new_blocks = align.generate_replacements(profile_blocks, job_text)

        # --- RENDERING (LAYOUT-SCHUTZ) ---
        logger.info("Schritt 5: Schreibe optimierte Inhalte (Layout-DNA wird erhalten)...")
        
        # Wir nutzen die neuen Texte (oder die alten bei Fehlern)
        final_content = new_blocks if new_blocks else profile_blocks

        for key, text in final_content.items():
            if key in shape_refs:
                ref = shape_refs[key]
                # Die neue 'safe'-Funktion nutzt XML-Cloning für perfekten Layout-Erhalt
                pptx_utils.replace_text_style_safe(prs, ref, text)

        # Ergebnis in Byte-Stream speichern
        out_stream = io.BytesIO()
        prs.save(out_stream)
        out_stream.seek(0)
        logger.info("Generierung abgeschlossen.")
        return out_stream.read()

    finally:
        # Temporäre Dateien löschen
        if os.path.exists(t_job.name):
            try:
                os.unlink(t_job.name)
            except Exception:
                pass
        if t_docx and os.path.exists(t_docx.name):
            try:
                os.unlink(t_docx.name)
            except Exception:
                pass