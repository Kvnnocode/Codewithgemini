# backend/app/main.py
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

# Ergänzung für backend/app/main.py [cite: 3]

@app.post("/api/feedback")
async def api_set_feedback(data: dict):
    """
    Erwartet: {"job_info": "...", "generated_text": "...", "rating": 1/-1, "comment": "..."}
    """
    try:
        from app.feedback_manager import save_feedback
        save_feedback(data["job_info"], data["generated_text"], data["rating"], data.get("comment", ""))
        return {"status": "Feedback gelernt"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Logging Setup für die Überwachung im Terminal
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SetcardAPI")

# --- PFAD-KONFIGURATION ---
# Berechnung der Pfade relativ zum Projekt-Root für maximale Portabilität
current_file = Path(__file__).resolve()
backend_app_dir = current_file.parent          # .../backend/app
backend_dir = backend_app_dir.parent           # .../backend
project_root = backend_dir.parent              # .../Setcard
FRONTEND_DIR = project_root / "frontend"

logger.info(f"--- SERVER START ---")
logger.info(f"Suche Frontend in: {FRONTEND_DIR}")

# Pfad-Erweiterung für lokale Modul-Imports
sys.path.append(str(backend_dir))

# Import der zentralen Geschäftslogik (Service)
try:
    from app.service import generate_setcard
except ImportError:
    try:
        from .service import generate_setcard
    except ImportError:
        from service import generate_setcard

# MIME-Type für PowerPoint-Dateien
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

# Initialisierung der FastAPI Instanz
app = FastAPI(
    title="Setcard Generator API",
    description="API zur automatisierten Erstellung von Consultant-Setcards basierend auf KI-Analyse."
)

# CORS-Einstellungen erlauben die Kommunikation zwischen Frontend und Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------------------------
# API ROUTEN
# -------------------------------------------------------------------------

@app.get("/api/health")
def api_health():
    """Diagnose-Endpunkt zur Prüfung der Server-Integrität."""
    return {
        "status": "ok", 
        "frontend_path": str(FRONTEND_DIR), 
        "frontend_exists": FRONTEND_DIR.exists()
    }

@app.post("/api/generate")
async def api_generate(
    job_pdf: UploadFile = File(..., description="Die Job-Ausschreibung als PDF"),
    profile_pptx: UploadFile = File(..., description="Die Setcard-Vorlage als PPTX"),
    langprofil_docx: UploadFile = File(default=None, description="Optionales Langprofil als DOCX"),
):
    """
    Zentraler Endpunkt für die Generierung einer optimierten Setcard.
    Nimmt die Quelldateien entgegen und liefert die fertige PPTX als Download zurück.
    """
    try:
        logger.info(f"API Request erhalten: Job='{job_pdf.filename}', PPTX='{profile_pptx.filename}'")
        
        # Dateien in den Arbeitsspeicher lesen
        job_bytes = await job_pdf.read()
        profile_bytes = await profile_pptx.read()
        lang_bytes = await langprofil_docx.read() if langprofil_docx else None

        # Validierung der Pflicht-Eingaben
        if not job_bytes or not profile_bytes:
            raise HTTPException(status_code=400, detail="Pflichtdateien (Job-PDF und Profil-PPTX) fehlen.")

        # Aufruf der Orchestrierungs-Logik im Service
        out_pptx_bytes = generate_setcard(job_bytes, profile_bytes, lang_bytes)

        if not out_pptx_bytes:
            raise HTTPException(status_code=500, detail="Die Generierung der Setcard ist fehlgeschlagen.")

        # Dynamischen Dateinamen für den Download generieren
        base_name = os.path.splitext(profile_pptx.filename)[0]
        filename = f"Optimiert_{base_name}.pptx"
        
        return Response(
            content=out_pptx_bytes,
            media_type=PPTX_MIME,
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
        
    except Exception as e:
        logger.exception("Unerwarteter Fehler im API-Endpunkt")
        return JSONResponse(status_code=500, content={"detail": str(e)})

# -------------------------------------------------------------------------
# FRONTEND ROUTING
# -------------------------------------------------------------------------

@app.get("/")
async def read_root():
    """Dient als Einstiegspunkt für den Browser und liefert das Frontend aus."""
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "error": "Frontend nicht gefunden", 
        "message": f"Die Datei index.html wurde unter {index_file} nicht gefunden. Prüfen Sie die Ordnerstruktur."
    }

# Stellt statische Dateien wie CSS, Bilder und JavaScript bereit
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")
else:
    logger.error(f"KRITISCHER FEHLER: Frontend-Ordner existiert nicht unter {FRONTEND_DIR}.")

if __name__ == "__main__":
    import uvicorn
    # Startet den Server lokal auf Port 8000
    uvicorn.run(app, host="0.0.0.0", port=8000)
