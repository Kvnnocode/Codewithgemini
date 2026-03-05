# backend/app/prompts.py 
from __future__ import annotations
from .feedback_manager import get_style_guidelines

def header_prompt_de(
    *,
    name: str,
    max_chars: int,
    max_sentences: int,
    job_text: str,
    old_setcard_text: str,
    langprofil_text: str,
    base_summary: str,
) -> str:
    """
    Erzeugt einen Header-Prompt, der subtile Professionalität erzwingt
    und aus vergangenem User-Feedback lernt.
    """
    # Dynamisches Lernen aus deinen Präferenzen
    learned_style = get_style_guidelines()

    job_text = (job_text or "")[:4000]
    old_setcard_text = (old_setcard_text or "")[:4000]
    langprofil_text = (langprofil_text or "")[:4000]
    base_summary = (base_summary or "")[:1200]

    return f"""
Du bist Senior Staffing-Strategist. Dein Ziel ist ein Header für {name}, der Professionalität ausstrahlt, ohne "pick-me" oder marktschreierisch zu wirken.

### DEIN INDIVIDUELLER STIL (Gelerntes Feedback):
{learned_style}

TONALITÄT (Leitplanken):
- Subtil, sachlich-fundiert, souverän.
- Keine Superlative, sondern belegbare Fakten-Kombinationen.
- "Bold" in der Aussagekraft, aber zurückhaltend in der Wortwahl.

STRUKTUR:
1. Satz: Fokus auf die Kern-Rolle und den Wertbeitrag für das Projekt.
2. Satz: Kombination aus methodischer Expertise und fachlichem Kontext.
3. Satz: Verfügbarkeit/Mobilität als pragmatischer Abschluss.

INPUTS:
A) AUSSCHREIBUNG: {job_text}
B) ALTE SETCARD: {old_setcard_text}
C) LANGPROFIL: {langprofil_text}
D) BUDGET: max_chars={max_chars}, max_sentences={max_sentences}

Gib nur JSON zurück: {{"header": "..."}}.
""".strip()

def skills_prompt_de(category: str, skills: list[str], job_text: str) -> str:
    """Behält die bestehende Logik für Skills bei."""
    return f"""
Kategorisiere und gewichte die folgenden Skills für den Bereich '{category}' basierend auf diesem Job:
{job_text[:2000]}

SKILLS: {", ".join(skills)}
Antworte im JSON-Format: {{"skills": ["Skill1", "Skill2"]}} (max 5 wichtigste).
""".strip()

def projects_prompt_de(project_text: str, job_text: str) -> str:
    """Behält die bestehende Logik für Projekte bei."""
    return f"""
Fasse das folgende Projekt extrem kurz und kundenwirksam für diesen Job zusammen:
JOB: {job_text[:1000]}
PROJEKT: {project_text}

Fokus: Rolle und messbarer Erfolg. Max 2 Sätze.
JSON: {{"summary": "..."}}
""".strip()
