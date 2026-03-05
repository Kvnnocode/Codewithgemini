# Dies ist das "Gehirn" der Anwendung.
# Es muss als Python-Server laufen (z.B. mit 'uvicorn backend_server:app --reload').
# Benötigte Libraries: fastapi, python-docx, pypdf, python-pptx, openai, uvicorn, python-multipart

import shutil
import os
import sys
import logging
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from docx import Document
from pypdf import PdfReader
from pptx import Presentation

# Logging Setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SetcardAPI")

app = FastAPI()

# CORS erlauben
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- PFAD KONFIGURATION ---
# Wir befinden uns in C:\Privat\Setcard\backend\backend_server.py
BASE_DIR = Path(__file__).resolve().parent  
FRONTEND_DIR = BASE_DIR.parent / "frontend" # C:\Privat\Setcard\frontend

# Füge das aktuelle Verzeichnis zum Python-Pfad hinzu, damit "app.service" gefunden wird
sys.path.append(str(BASE_DIR))

logger.info(f"Backend läuft in: {BASE_DIR}")
logger.info(f"Frontend erwartet in: {FRONTEND_DIR}")

# Temporäre Ordner
UPLOAD_DIR = Path("temp_uploads")
OUTPUT_DIR = Path("temp_output")
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# --- LOGIK IMPORT (Real vs. Mock) ---
USE_REAL_LOGIC = False
real_generate_setcard = None

try:
    # Wir versuchen, die echte Logik aus deinem app-Ordner zu laden
    from app.service import generate_setcard as service_fn
    real_generate_setcard = service_fn
    USE_REAL_LOGIC = True
    logger.info("✅ ECHTE Logik (app.service) erfolgreich geladen!")
except ImportError as e:
    logger.warning(f"⚠️ Konnte echte Logik nicht laden ({e}). Nutze Fallback-Modus.")
except Exception as e:
    logger.error(f"⚠️ Fehler beim Import der Logik: {e}")

# --- HILFSFUNKTIONEN (Fallback) ---

def extract_text_from_docx(path):
    try:
        doc = Document(path)
        return "\n".join([para.text for para in doc.paragraphs])
    except Exception as e:
        logger.error(f"Fehler bei DOCX Extraktion: {e}")
        return ""

def extract_text_from_pdf(path):
    try:
        reader = PdfReader(path)
        return "\n".join([page.extract_text() for page in reader.pages])
    except Exception as e:
        logger.error(f"Fehler bei PDF Extraktion: {e}")
        return ""

def ai_rephrasing_logic_mock(profil_text, ausschreibung_text):
    """Fallback, falls echte KI-Logik fehlt."""
    return {
        "title": "Senior Cloud Architect (Azure/AWS)",
        "summary": "Erfahrener Cloud-Architekt mit Fokus auf Legacy-Ablösung...",
        "top_skills": ["Cloud Migration", "Java Spring Boot", "Legacy Modernization"],
    }

def fill_powerpoint_mock(template_path, data, output_path):
    prs = Presentation(template_path)
    # Annahme: Setcard ist auf Folie 1
    if len(prs.slides) > 0:
        slide = prs.slides[0] 
        for shape in slide.shapes:
            if not shape.has_text_frame: continue
            text = shape.text_frame.text
            if "TITEL" in text: shape.text_frame.text = data["title"]
            elif "BESCHREIBUNG" in text: shape.text_frame.text = data["summary"]
    prs.save(output_path)

# --- API ENDPUNKTE ---

@app.post("/api/generate")
async def generate_setcard(
    profile_pptx: UploadFile = File(...),
    job_pdf: UploadFile = File(...),
    langprofil_docx: UploadFile = File(default=None)
):
    try:
        logger.info(f"Request erhalten: PDF={job_pdf.filename}, PPTX={profile_pptx.filename}")

        # 1. Dateien lesen (Bytes für echte Logik, Datei-Speichern für Mock)
        job_bytes = await job_pdf.read()
        pptx_bytes = await profile_pptx.read()
        docx_bytes = await langprofil_docx.read() if langprofil_docx else None

        if USE_REAL_LOGIC and real_generate_setcard:
            # --- ECHTE LOGIK ---
            logger.info("Starte Generierung mit app.service...")
            out_bytes = real_generate_setcard(
                job_pdf_bytes=job_bytes,
                profile_pptx_bytes=pptx_bytes,
                langprofil_docx_bytes=docx_bytes
            )
            
            output_filename = f"Optimized_{profile_pptx.filename}"
            return Response(
                content=out_bytes,
                media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                headers={"Content-Disposition": f"attachment; filename={output_filename}"}
            )
        
        else:
            # --- FALLBACK LOGIK (Mock) ---
            logger.info("Nutze Mock-Logik (Fallback)...")
            
            # Reset cursor für Fallback-Speichern
            await job_pdf.seek(0)
            await profile_pptx.seek(0)
            
            pptx_path = UPLOAD_DIR / profile_pptx.filename
            pdf_path = UPLOAD_DIR / job_pdf.filename
            
            with open(pptx_path, "wb") as buffer:
                shutil.copyfileobj(profile_pptx.file, buffer)
            with open(pdf_path, "wb") as buffer:
                shutil.copyfileobj(job_pdf.file, buffer)
                
            docx_path = None
            if langprofil_docx:
                await langprofil_docx.seek(0)
                docx_path = UPLOAD_DIR / langprofil_docx.filename
                with open(docx_path, "wb") as buffer:
                    shutil.copyfileobj(langprofil_docx.file, buffer)

            # Mock Prozess
            profil_text = extract_text_from_docx(docx_path) if docx_path else ""
            ausschreibung_text = extract_text_from_pdf(pdf_path)
            optimized_content = ai_rephrasing_logic_mock(profil_text, ausschreibung_text)
            
            output_filename = f"Optimized_{profile_pptx.filename}"
            output_path = OUTPUT_DIR / output_filename
            fill_powerpoint_mock(pptx_path, optimized_content, output_path)

            return FileResponse(
                path=output_path, 
                filename=output_filename, 
                media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation'
            )

    except Exception as e:
        logger.error(f"Fehler: {str(e)}")
        # Stacktrace loggen für Debugging
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"detail": f"Server Error: {str(e)}"})

# --- FRONTEND ROUTING ---

@app.get("/")
async def read_root():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(status_code=404, content={"error": f"Frontend nicht gefunden in {index_file}"})
    return FileResponse(index_file)

# Statische Dateien (CSS, JS)
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    # WICHTIG: Port 8000
    uvicorn.run(app, host="0.0.0.0", port=8000)