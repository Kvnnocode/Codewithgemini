from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional


def _safe_json_extract(s: str) -> Optional[Dict[str, Any]]:
    s = (s or "").strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj
    except Exception:
        return None
    return None


def _strip_quotes(s: str) -> str:
    s = (s or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1].strip()
    return s


def _contains_ellipsis(text: str) -> bool:
    t = text or ""
    return ("..." in t) or ("…" in t)


def _validate_header_basic(header: str, *, max_chars: int, name: str) -> Optional[str]:
    h = _strip_quotes((header or "").strip())
    if not h:
        return "empty"
    if len(h) > max_chars:
        return "too_long"
    if _contains_ellipsis(h):
        return "contains_ellipsis"
    if name and name.lower() not in h.lower():
        return "missing_name"
    if re.search(r"\d", h):
        return "contains_digits"
    return None


def _cleanup_header(text: str, *, name: str, max_chars: int) -> str:
    t = (text or "").strip()
    t = re.sub(r"\s+", " ", t).strip()

    # Fix common artifacts
    t = re.sub(r"\b[Ff]uer\s+f[üu]r\b", "für", t)
    t = re.sub(r"\bf[üu]r\s+f[üu]r\b", "für", t)
    t = re.sub(r"\binkl\.\b", "inklusive", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)

    # Ensure final punctuation
    if t and t[-1] not in ".!?":
        t += "."

    # Keep the name only once (at the beginning). Do NOT guess gender; avoid pronouns.
    if name:
        pattern = re.compile(rf"\b{re.escape(name)}\b", re.I)
        matches = list(pattern.finditer(t))
        if len(matches) >= 2:
            first_end = matches[0].end()
            tail = t[first_end:]
            # Remove further occurrences cleanly
            tail = pattern.sub("", tail)
            t = (t[:first_end] + tail)
            t = re.sub(r"\s{2,}", " ", t).strip()
            t = re.sub(r"\s+([,.;:!?])", r"\1", t)

    # Enforce max_chars by trimming at word boundary (last resort)
    if len(t) > max_chars:
        t = t[:max_chars].rstrip()
        t = t.rsplit(" ", 1)[0].rstrip(" ,;:") + "."

    return t


def _build_header_prompt_de(
    *,
    name: str,
    job_text: str,
    base_summary: str,
    evidence_lines: List[str],
    max_chars: int,
) -> str:
    # Keep the prompt compact: pass only job + base_summary + TOP evidence lines.
    ev = [e.strip() for e in (evidence_lines or []) if (e or "").strip()]
    ev = ev[:18]

    lines: List[str] = []
    lines.append("Du bist Senior Staffing-Strategist und Profil-Writer fuer Consulting-Setcards.")
    lines.append('Antworte ausschliesslich als JSON: {"header":"..."} (nur dieses Feld).')
    lines.append("")
    lines.append("AUFGABE: Schreibe einen Header, der sich sichtbar an der Ausschreibung orientiert und Lust macht weiterzulesen.")
    lines.append("Nutze nur belegbare Inhalte aus EVIDENCE. Formuliere fluessig und professionell, nicht wie zusammenkopierte Fragmente.")
    lines.append("")
    lines.append("HARTE REGELN:")
    lines.append("- Evidence-only: Behaupte nur Inhalte, die in EVIDENCE stehen. Ausschreibung ist nur Priorisierung/Tonalitaet, nie Faktenquelle.")
    lines.append("- Keine Zahlen/Jahre/Dauerangaben. Keine Ellipsen (drei Punkte). Keine Wortabbrueche.")
    lines.append(f'- Name "{name}" genau einmal am Anfang. Danach keine Namenswiederholung und keine Pronomen (kein Sie/Er).')
    lines.append(f"- Maximal {max_chars} Zeichen inkl. Leerzeichen. Nutze 90-100% des Budgets, aber ohne Buzzword-Salat.")
    lines.append("- Keine Substantivketten: Jede Aussage braucht ein Verb. Maximal zwei Kommata pro Satz; sonst in zwei Saetze teilen.")
    lines.append("- Keine Floskeln wie 'Damit passt ...'. Kein 'inkl.' (schreibe 'inklusive').")
    lines.append("")
    lines.append("AUSSCHREIBUNG (JOB_TEXT):")
    lines.append(job_text.strip())
    lines.append("")
    lines.append("AKTUELLER HEADER (BASE_SUMMARY) – nur als Ausgangspunkt, nicht kopieren:")
    lines.append((base_summary or "").strip())
    lines.append("")
    lines.append("EVIDENCE (belegbare Facetten aus Profil/Projekten):")
    for e in ev:
        lines.append(f"- {e}")
    lines.append("")
    lines.append("OUTPUT: Gib nur das JSON aus.")
    return "\n".join(lines)


def _call_openai_json(prompt: str) -> Optional[Dict[str, Any]]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = (os.getenv("OPENAI_MODEL", "") or "gpt-4o-mini").strip() or "gpt-4o-mini"

    import requests

    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": 'Antworte ausschliesslich als JSON {"header":"..."}.'},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.35,
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        data = r.json()
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        content = msg.get("content") or ""
        return _safe_json_extract(content)
    except Exception:
        return None


def polish_header(
    *,
    name: str,
    base_summary: str,
    evidence_lines: List[str],
    job_text: str,
    max_chars: int,
) -> Optional[str]:
    """
    Called from generate.py.
    Returns a polished header or None (caller falls back to deterministic).
    """
    prompt = _build_header_prompt_de(
        name=name,
        job_text=job_text or "",
        base_summary=base_summary or "",
        evidence_lines=evidence_lines or [],
        max_chars=max_chars,
    )

    obj = _call_openai_json(prompt)
    if not obj:
        return None

    header = obj.get("header")
    if not isinstance(header, str):
        return None

    header = _strip_quotes(header.strip())
    header = _cleanup_header(header, name=name, max_chars=max_chars)

    reason = _validate_header_basic(header, max_chars=max_chars, name=name)
    if reason is not None:
        return None

    return header
