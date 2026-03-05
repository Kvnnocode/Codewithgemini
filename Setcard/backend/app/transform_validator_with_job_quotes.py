from __future__ import annotations

"""
transform_validator.py (v3 - job_quote evidence)

Deterministic validation for LLM-produced transform plans.

Goals:
- Enforce "no hallucination" and "no partner changes" at runtime.
- Allow controlled rephrasing ONLY within the semantic bounds of the referenced source texts.
- Enforce evidence discipline: every change must cite job quote IDs.

Evidence rules (hard):
- evidence.setcard_ids must match from_ids exactly (same elements, same order).
- For any op other than 'keep', evidence.job_quote_ids must contain 1-3 items.
- For 'keep', evidence.job_quote_ids may be empty.

Rephrase safety:
- Candidate tokens are accepted if they are either:
  a) present in the source token set, OR
  b) in the same approved synonym group as a source token, OR
  c) listed as safe filler (connectors / generic words)
- Hard-block years, "X Jahre", "fließend", "native", etc.

If uncertain -> reject the operation. Caller should fall back to offline mode.
"""

import re
from typing import Any, Dict, List, Tuple


WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9+./\-]{1,}")
YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
JOB_QUOTE_ID_RE = re.compile(r"^JQ\d{3}$")


SAFE_FILLER = {
    "und", "oder", "sowie", "inkl", "inklusive", "insbesondere", "zudem", "u", "bzw",
    "im", "in", "am", "an", "auf", "für", "der", "die", "das", "mit", "von", "zu", "als", "bei", "aus", "bis", "nach",
    "ins", "zur", "zum", "durch", "über",
    "fokus", "schwerpunkt", "kontext", "umfeld",
    "erfahrung", "kompetenz", "kenntnisse", "praxis", "stark", "komplex", "reguliert",
    "endtoend", "end", "to", "e2e",
}

BANNED_PATTERNS = [
    re.compile(r"\b\d+\s*(jahre|jahr)\b", re.IGNORECASE),
    re.compile(r"\bfließend\b", re.IGNORECASE),
    re.compile(r"\bnative\b", re.IGNORECASE),
]

SYNONYM_GROUPS = [
    {"umsetzung", "implementierung", "realisierung", "einführung"},
    {"optimierung", "verbesserung", "weiterentwicklung", "verfeinerung"},
    {"analyse", "auswertung", "bewertung"},
    {"konzeption", "design", "ausarbeitung"},
    {"steuerung", "leitung", "koordination"},
    {"stakeholder", "stakeholdermanagement", "schnittstellenmanagement", "abstimmung"},
    {"anforderungen", "requirements", "requirement", "anforderungsmanagement"},
    {"requirementsengineering", "requirements-engineering", "requirementengineering", "requirement-engineering"},
    {"test", "testen", "testmanagement", "qualitätssicherung", "qs"},
    {"migration", "datenmigration", "überführung"},
    {"agil", "scrum", "kanban"},
    {"workshop", "workshops", "moderation", "facilitation"},
    {"dokumentation", "doku", "dokumentieren"},
    {"konfiguration", "parametrisierung", "customizing"},
]


class ValidationError(RuntimeError):
    pass


def _norm(s: str) -> str:
    return (s or "").replace("\u00a0", " ").strip()


def _tokenize(s: str) -> List[str]:
    return [t.lower() for t in WORD_RE.findall(_norm(s))]


def _banned_found(s: str) -> bool:
    if YEAR_RE.search(s):
        return True
    for pat in BANNED_PATTERNS:
        if pat.search(s):
            return True
    return False


def _normalize_variants(tok: str) -> str:
    if tok.endswith("en") and len(tok) > 4:
        return tok[:-2]
    if tok.endswith("e") and len(tok) > 4:
        return tok[:-1]
    if tok.endswith("s") and len(tok) > 4:
        return tok[:-1]
    return tok


def _build_synonym_map() -> Dict[str, str]:
    m: Dict[str, str] = {}
    for i, grp in enumerate(SYNONYM_GROUPS, start=1):
        gid = f"g{i}"
        for t in grp:
            m[t.lower()] = gid
    return m


_SYNONYM_MAP = _build_synonym_map()


def _canon(tok: str) -> str:
    t = _normalize_variants(tok.lower())
    return _SYNONYM_MAP.get(t, t)


def _canon_set(text: str) -> set[str]:
    out = set()
    for t in _tokenize(text):
        out.add(_canon(t))
    return out


def _is_partner_target(target: str) -> bool:
    t = (target or "").lower()
    return "partner" in t and ("project" in t or "projects" in t)


def _evidence_setcard_ids_ok(evidence: Dict[str, Any], from_ids: List[str]) -> bool:
    sc = evidence.get("setcard_ids")
    if not isinstance(sc, list):
        return False
    if len(sc) != len(from_ids):
        return False
    return all(isinstance(a, str) and a == b for a, b in zip(sc, from_ids))


def _evidence_job_quotes_ok(op_type: str, evidence: Dict[str, Any]) -> Tuple[bool, str]:
    jq = evidence.get("job_quote_ids")
    if not isinstance(jq, list):
        return False, "evidence.job_quote_ids missing"
    if op_type == "keep":
        # allow empty or up to 3 (harmless)
        if len(jq) > 3:
            return False, "too many job_quote_ids for keep"
        for x in jq:
            if not isinstance(x, str) or not JOB_QUOTE_ID_RE.match(x):
                return False, "invalid job_quote_id format"
        return True, ""
    # for changes: require 1-3
    if not (1 <= len(jq) <= 3):
        return False, "job_quote_ids must be 1-3 for changes"
    for x in jq:
        if not isinstance(x, str) or not JOB_QUOTE_ID_RE.match(x):
            return False, "invalid job_quote_id format"
    return True, ""


def _sanitize_operation(op: Dict[str, Any], setcard_index: Dict[str, str]) -> Dict[str, Any]:
    target = op.get("target", "")
    op_type = op.get("op", "")
    from_ids = op.get("from_ids", []) or []
    to_text = op.get("to_text", "")
    evidence = op.get("evidence", {})

    if not isinstance(target, str) or not target.strip():
        raise ValidationError("Operation missing target")
    if op_type not in ("keep", "reorder", "rephrase", "remove"):
        raise ValidationError("Operation has invalid op")
    if not isinstance(from_ids, list) or not from_ids:
        raise ValidationError("Operation missing from_ids")
    if not isinstance(evidence, dict):
        raise ValidationError("Operation evidence missing")

    # Evidence rules
    if not _evidence_setcard_ids_ok(evidence, from_ids):
        raise ValidationError("evidence.setcard_ids must equal from_ids")
    ok, msg = _evidence_job_quotes_ok(op_type, evidence)
    if not ok:
        raise ValidationError(msg)

    src_texts: List[str] = []
    for sid in from_ids:
        if not isinstance(sid, str) or sid not in setcard_index:
            raise ValidationError(f"Unknown source id: {sid}")
        src_texts.append(setcard_index[sid])

    source_concat = "\n".join([_norm(t) for t in src_texts if _norm(t)])

    if _is_partner_target(target):
        if op_type != "keep":
            raise ValidationError("Project partner must be keep")
        return {"target": target, "op": "keep", "from_ids": from_ids, "evidence": evidence}

    if op_type in ("keep", "reorder", "remove"):
        if to_text and isinstance(to_text, str) and _norm(to_text):
            raise ValidationError("to_text not allowed for keep/reorder/remove")
        return {"target": target, "op": op_type, "from_ids": from_ids, "evidence": evidence}

    # rephrase
    if not isinstance(to_text, str) or not _norm(to_text):
        raise ValidationError("rephrase requires to_text")
    cand = _norm(to_text)

    if _banned_found(cand):
        raise ValidationError("banned pattern found in to_text")

    src = _canon_set(source_concat)
    cand_tokens = _canon_set(cand)

    filler_canon = {_canon(t) for t in SAFE_FILLER}
    cand_core = {t for t in cand_tokens if t not in filler_canon and len(t) >= 3}

    new = cand_core - src
    if new:
        raise ValidationError(f"New tokens introduced: {sorted(list(new))[:20]}")

    return {"target": target, "op": "rephrase", "from_ids": from_ids, "to_text": cand, "evidence": evidence}


def validate_transform_plan(plan: Dict[str, Any], setcard_index: Dict[str, str]) -> Dict[str, Any]:
    if not isinstance(plan, dict):
        raise ValidationError("Plan is not a dict")

    ops = plan.get("operations")
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Plan missing operations")

    sanitized_ops: List[Dict[str, Any]] = []
    errors: List[str] = []

    for op in ops:
        if not isinstance(op, dict):
            errors.append("non-dict operation")
            continue
        try:
            sanitized_ops.append(_sanitize_operation(op, setcard_index))
        except Exception as e:
            errors.append(str(e))
            continue

    return {
        "plan_version": plan.get("plan_version", "v1"),
        "operations": sanitized_ops,
        "validation": {
            "accepted": len(sanitized_ops),
            "rejected": len(ops) - len(sanitized_ops),
            "errors": errors[:50],
        },
    }
