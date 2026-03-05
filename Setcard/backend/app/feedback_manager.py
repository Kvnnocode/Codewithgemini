# backend/app/feedback_manager.py
import json
from pathlib import Path

FEEDBACK_FILE = Path("user_preferences.json")

def save_feedback(job_context: str, generated_text: str, rating: int, comment: str = ""):
    """
    rating: 1 (top), -1 (flop)
    """
    data = []
    if FEEDBACK_FILE.exists():
        data = json.loads(FEEDBACK_FILE.read_text())
    
    data.append({
        "job_context": job_context[:200], # Kurzform für den Abgleich
        "text": generated_text,
        "rating": rating,
        "comment": comment
    })
    FEEDBACK_FILE.write_text(json.dumps(data, indent=2))

def get_style_guidelines():
    """
    Liest alle Feedbacks und erstellt eine dynamische Liste von 
    'Do's' und 'Don'ts' basierend auf deinen Bewertungen.
    """
    if not FEEDBACK_FILE.exists():
        return "Keine Präferenzen gespeichert. Sei subtil und professionell."

    data = json.loads(FEEDBACK_FILE.read_text())
    likes = [d for d in data if d['rating'] == 1]
    dislikes = [d for d in data if d['rating'] == -1]

    guidelines = "BASIEREND AUF USER-FEEDBACK LERNE:\n"
    if likes:
        guidelines += "POSITIV (Mach mehr davon):\n"
        for l in likes[-3:]: # Die letzten 3 Erfolge
            guidelines += f"- '{l['text'][:150]}...' (Grund: {l.get('comment', 'Gefiel dem User')})\n"
    
    if dislikes:
        guidelines += "NEGATIV (Vermeide das unbedingt):\n"
        for d in dislikes[-3:]:
            guidelines += f"- VERMEIDE: '{d['text'][:150]}...' (Grund: {d.get('comment', 'Zu unprofessionell')})\n"
            
    return guidelines
