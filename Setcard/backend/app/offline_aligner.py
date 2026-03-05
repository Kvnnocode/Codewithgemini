# backend/app/offline_aligner.py
from __future__ import annotations

import os
import re
from collections import Counter
from typing import Dict, List, Tuple, Set, Optional

from .header_llm import generate_header_via_openai

"""
offline_aligner.py

Deterministische, halluzinationsfreie Ausrichtung einer bestehenden Setcard
an eine Ausschreibung.

Wichtig:
- Keine neuen Fakten, keine Umformulierung. Nur Reordering bestehender Zeilen.
- Projektpartner bleibt unverändert.
- Rollen können nur umsortiert werden (wenn als kommaseparierte Liste vorhanden).
- Aufgaben/Erfolge werden nur umsortiert (Zeilen bleiben Zeilen, keine neuen Zeilen).

Diese Datei ist bewusst unabhängig von OpenAI/LLM (außer für den Header-Versuch).
"""

WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9\-]{2,}")

STOPWORDS = {
    "diese", "dabei", "sowie", "oder", "sind", "wird", "werden", "auch", "mehr", "sehr", "ihre", "unser", "unsere",
    "durch", "über", "eine", "einen", "einem", "einer", "sich", "soll", "kann", "muss", "inklusive", "inkl", "zudem",
    "projekt", "projekten", "kunden", "kundin", "team", "teams", "aufgaben", "rolle", "rollen", "bereich", "system",
    "prozesse", "prozess", "microsoft", "adesso", "gmbh", "ag", "kg", "mbh", "co", "seit", "beim", "unter", "nach"
}

def _tokenize(text: str) -> List[str]:
    """Extrahiert Wörter und filtert Stoppwörter heraus."""
    return [w.lower() for w in WORD_RE.findall(text or "") if w.lower() not in STOPWORDS]

def extract_job_terms(job_text: str) -> Tuple[List[str], Set[str]]:
    """Gibt eine Liste der wichtigsten Begriffe (häufigste zuerst) und ein Set zurück."""
    toks = _tokenize(job_text)
    counts = Counter(toks)
    # Top 50 Begriffe extrahieren
    common = [w for w, c in counts.most_common(50)]
    return common, set(common)

def _score_line(line: str, kw_set: Set[str]) -> int:
    """Berechnet, wie viele Job-Keywords in einer Zeile enthalten sind."""
    toks = set(_tokenize(line))
    return len(toks.intersection(kw_set))

def align_skills(block_text: str, kw_set: Set[str]) -> str:
    """Sortiert Skills so, dass relevante Treffer oben stehen, behält aber Kategorien bei."""
    lines = [ln.strip() for ln in block_text.splitlines() if ln.strip()]
    if not lines:
        return ""
    
    # Bekannte Überschriften in adesso Setcards
    headers = {"Branchenkenntnisse", "Fachliche Kompetenz", "Technische Kompetenz"}
    
    output = []
    buffer = []
    
    def flush_buffer():
        if not buffer: return
        # Buffer nach Relevanz sortieren
        scored = [(_score_line(l, kw_set), i, l) for i, l in enumerate(buffer)]
        # Sortierung: Score absteigend, dann ursprünglicher Index aufsteigend (stabile Sortierung)
        scored.sort(key=lambda x: (-x[0], x[1]))
        output.extend([x[2] for x in scored])
        buffer.clear()

    for line in lines:
        clean = line.strip().rstrip(":")
        # Wenn die Zeile wie eine Überschrift aussieht
        if clean in headers or (len(clean) < 30 and not line.startswith(("-", "•", ">"))):
            flush_buffer()
            output.append(line)
        else:
            buffer.append(line)
            
    flush_buffer()
    return "\n".join(output)

def align_achievements(block_text: str, kw_set: Set[str]) -> str:
    """Sortiert Bulletpoints innerhalb eines Blocks nach ihrer Relevanz zur Ausschreibung."""
    lines = [ln.strip() for ln in block_text.splitlines() if ln.strip()]
    scored = [(_score_line(l, kw_set), i, l) for i, l in enumerate(lines)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return "\n".join([x[2] for x in scored])

def align_projects(block_text: str, kw_set: Set[str]) -> str:
    """
    Sortiert Rollen innerhalb eines Projekts.
    Unterstützt sowohl Listen als auch kommaseparierte Rollen.
    """
    if "," in block_text and len(block_text.splitlines()) <= 2:
        parts = [p.strip() for p in block_text.split(",") if p.strip()]
        scored = [(_score_line(p, kw_set), i, p) for i, p in enumerate(parts)]
        scored.sort(key=lambda x: (-x[0], x[1]))
        return ", ".join([x[2] for x in scored])
    
    return align_achievements(block_text, kw_set)

def _infer_name(summary_text: str) -> str:
    """Versucht, den Namen aus dem Summary-Text zu extrahieren."""
    return "Consultant"

def _pick_header_evidence_lines(profile_blocks: Dict[str, str], job_text: str) -> List[str]:
    """Sammelt relevante Sätze aus dem Profil als Grundlage für den Header-Generator."""
    lines = []
    summary = profile_blocks.get("summary", "")
    if summary:
        parts = re.split(r'(?<=[.!?])\s+', summary)
        lines.extend([s.strip() for s in parts if len(s.strip()) > 20])
        
    skills = profile_blocks.get("skills", "")
    if skills:
        parts = skills.replace("\n", ",").split(",")
        lines.extend([s.strip() for s in parts if len(s.strip()) > 5])
        
    return lines[:20]

def generate_replacements(profile_blocks: Dict[str, str], job_text: str) -> Dict[str, str]:
    """
    Erzeugt Ersatztexte für alle Blöcke.
    Nutzt standardmäßig deterministisches Alignment (Sortierung).
    """
    _, kw_set = extract_job_terms(job_text)

    out: Dict[str, str] = {}
    for k, v in profile_blocks.items():
        if k == "summary":
            max_chars = int(os.getenv("HEADER_MAX_CHARS", "560") or "560")
            evidence_lines = _pick_header_evidence_lines(profile_blocks, job_text)
            name = _infer_name(profile_blocks.get("summary", "") or "")
            
            hdr, _reason = generate_header_via_openai(
                name=name,
                job_text=job_text,
                evidence_lines=evidence_lines,
                max_chars=max_chars,
            )
            out[k] = hdr if hdr else (profile_blocks.get("summary") or "")
            continue
            
        if k == "skills":
            out[k] = align_skills(v, kw_set)
        elif k.startswith("achievements"):
            out[k] = align_achievements(v, kw_set)
        elif k.startswith("projects"):
            out[k] = align_projects(v, kw_set)
        else:
            out[k] = (v or "").strip()

    return out