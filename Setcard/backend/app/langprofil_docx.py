from __future__ import annotations

import re
from typing import List, Optional, Tuple


def _load_docx_document():
    try:
        from docx import Document  # type: ignore
        return Document
    except Exception as e:
        raise RuntimeError(
            "python-docx is required to read Langprofil .docx. Install with: pip install python-docx"
        ) from e


def read_docx_text(path: str) -> str:
    Document = _load_docx_document()
    doc = Document(path)
    parts: List[str] = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if t:
            parts.append(t)
    return "\n".join(parts).strip()


def _normalize_line(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def pick_relevant_evidence_lines(langprofil_text: str, job_text: str, limit: int = 50) -> List[str]:
    """Pick lines from Langprofil likely relevant to the job.

    This is intentionally conservative (no invention): only returns verbatim lines from the docx text.
    """
    lt = (langprofil_text or "").splitlines()
    lt = [_normalize_line(x) for x in lt if _normalize_line(x)]
    if not lt:
        return []

    # Build simple keyword set from job text
    jt = _normalize_line(job_text)
    # keywords: words length>=4, german chars allowed
    words = re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", jt)
    keywords = set(w.lower() for w in words)

    scored: List[Tuple[int, str]] = []
    for line in lt:
        low = line.lower()
        score = 0
        # count keyword hits, cap to avoid long lines dominating
        for kw in keywords:
            if kw in low:
                score += 1
        if score:
            scored.append((score, line))

    scored.sort(key=lambda x: (-x[0], len(x[1])))
    out: List[str] = []
    seen = set()
    for _, line in scored:
        k = line.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(line)
        if len(out) >= limit:
            break

    return out
