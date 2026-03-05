from __future__ import annotations
from typing import Dict, List
import re

WORD = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9+./\-]{2,}")

def _tok(s: str) -> List[str]:
    return [t.lower() for t in WORD.findall(s or "")]

def score_fit(setcard_items: Dict[str, str], job_terms: Dict[str, List[str]], top_k: int = 8) -> Dict[str, float]:
    jt = set(job_terms.get("common", []) + job_terms.get("keywords", []))
    scores: Dict[str, float] = {}
    for sid, txt in setcard_items.items():
        toks = set(_tok(txt))
        scores[sid] = float(len(toks & jt))
    return dict(sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k])
