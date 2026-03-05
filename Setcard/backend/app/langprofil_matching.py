from __future__ import annotations

"""
Job ↔ Langprofil matching utilities (deterministic).

Key properties:
- Capability claims are evidence-driven (from profile/setcard/langprofil text)
- Job context (e.g., "Ablösung Legacy-App") may be referenced as the target project goal,
  without claiming prior execution
- Strong domain terms are filtered unless the job text contains them (prevents "Versicherung"
  noise in energy/public/industry jobs)
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Set

WS_RE = re.compile(r"\s+")
BULLET_RE = re.compile(r"^[•\-\u2022]\s*")

def _norm(s: str) -> str:
    return WS_RE.sub(" ", (s or "").replace("\u00a0", " ").strip())

def _tokenize(s: str) -> List[str]:
    s = _norm(s).lower()
    s = re.sub(r"[^a-z0-9äöüß]+", " ", s, flags=re.IGNORECASE)
    toks = [t for t in s.split() if len(t) >= 4]
    return toks

CONCEPTS: Dict[str, List[str]] = {
    "projektmanagement": ["it-projektmanagement", "projektmanagement", "projektplanung", "arbeitspakete", "aussteuerung", "steuerung", "projektleitung"],
    "requirements": ["requirements engineering", "requirements-engineering", "requirements", "anforderungsanalyse", "anforderungsmanagement", "business analyse", "business analyse"],
    "workshops": ["anforderungsworkshops", "workshops", "workshop", "abstimmungstermine", "abstimmungen", "moderation"],
    "stakeholder": ["stakeholder-management", "stakeholder", "konfliktbewältigung", "konfliktmanagement", "kommunikation"],
    "web": ["webanwendung", "webentwicklung", "webentwicklungsprojekte", "web-app", "webapplikation", "frontend", "backend", "api"],
    "legacy": ["legacy", "fat client", "fat-client", "ablösung", "abloesung", "modernisierung"],
    "test": ["testcases", "testfälle", "test", "abnahme", "qualitätssicherung", "qs"],
    "rollout_betrieb": ["rollout", "go-live", "betrieb", "übergabe", "uebergabe", "überführung", "betriebsteam"],
    "dokumentation": ["dokumentation", "doku", "nutzerhandbuch", "schulungsunterlagen", "handbuch"],
    "utilities": ["energie", "utilities", "e.on", "bayernwerk", "energieversorgungsunternehmen", "netz"],
    "tools": ["jira", "confluence", "azure devops", "ado"],
    "analyse": ["analyse", "analytisch", "konzeption", "konzeptionell", "ist-analyse"],
}

CONCEPT_WEIGHT: Dict[str, int] = {
    "projektmanagement": 4,
    "requirements": 4,
    "web": 4,
    "legacy": 4,
    "workshops": 3,
    "stakeholder": 3,
    "test": 2,
    "rollout_betrieb": 2,
    "dokumentation": 2,
    "tools": 1,
    "analyse": 1,
    "utilities": 1,
}

# Strong domain vocab that should NOT leak into unrelated job contexts
INSURANCE_TERMS = [
    "versicherung", "versicherungswirtschaft", "lebensversicherung", "komposit", "bav",
    "betriebliche altersvorsorge", "pensionskasse", "rente", "riester", "bu-",
]

@dataclass(frozen=True)
class JobModel:
    must_have_lines: List[str]
    task_lines: List[str]
    tokens: Set[str]
    text_lc: str  # full job text normalized lowercase (for domain/context checks)

def parse_job_model(job_text: str) -> JobModel:
    raw_lines = [_norm(ln) for ln in (job_text or "").splitlines()]
    lines = [ln for ln in raw_lines if ln]

    task_lines: List[str] = []
    for ln in lines:
        if ln.startswith("•"):
            task_lines.append(_norm(BULLET_RE.sub("", ln)))

    must_lines: List[str] = []
    try:
        start = next(i for i, ln in enumerate(lines) if "must-have" in ln.lower())
    except StopIteration:
        start = -1
    end = -1
    if start != -1:
        for j in range(start + 1, len(lines)):
            if "wünschenswert" in lines[j].lower() or "wuenschenswert" in lines[j].lower():
                end = j
                break
        if end == -1:
            end = len(lines)
        for ln in lines[start:end]:
            if "must-have" in ln.lower():
                continue
            if ln.endswith(":") and len(ln) < 40:
                continue
            if ln.lower().startswith(("wünschenswert", "wuenschenswert")):
                continue
            must_lines.append(ln)

    tokens: Set[str] = set()
    for ln in task_lines + must_lines:
        tokens.update(_tokenize(ln))

    text_lc = _norm("\n".join(lines)).lower()
    return JobModel(must_have_lines=must_lines, task_lines=task_lines, tokens=tokens, text_lc=text_lc)

def score_text_against_job(text: str, job: JobModel) -> int:
    t = _norm(text).lower()
    if not t:
        return 0
    sc = 0
    toks = set(_tokenize(t))
    sc += 2 * len(toks & job.tokens)
    for concept, syns in CONCEPTS.items():
        w = CONCEPT_WEIGHT.get(concept, 1)
        for s in syns:
            if s and s in t:
                sc += w
                break
    return sc

def score_project(project, job: JobModel) -> int:
    sc = 0
    for ln in project.description:
        sc += score_text_against_job(ln, job)
    for ln in project.tasks:
        sc += score_text_against_job(ln, job)
    for ln in project.skills:
        sc += score_text_against_job(ln, job)
    return sc

def top_projects(projects: List, job: JobModel, *, top_n: int = 3) -> List:
    ranked = [(score_project(p, job), i, p) for i, p in enumerate(projects)]
    ranked.sort(key=lambda x: (-x[0], x[1]))
    top = [p for sc, _, p in ranked[:top_n] if sc > 0]
    return top or projects[:top_n]

def is_noise_line(s: str) -> bool:
    t = _norm(s)
    if not t:
        return True
    if t in ("...", "…"):
        return True
    if len(t) <= 2:
        return True
    return False

def compress_parentheses(s: str) -> str:
    t = _norm(s)
    if "(" not in t or ")" not in t:
        return t
    def repl(m):
        inner = _norm(m.group(1))
        if not inner:
            return ""
        if len(inner) > 34:
            return ""
        return " " + inner
    t2 = re.sub(r"\s*\(([^)]*)\)", repl, t)
    return _norm(t2)

def clean_line_for_output(s: str) -> str:
    t = _norm(s)
    t = t.replace("…", "").replace("...", "")
    t = _norm(t)
    t = compress_parentheses(t)
    return t

def extract_skill_candidates_from_project(project) -> List[str]:
    out: List[str] = []
    for s in project.skills:
        out.append(clean_line_for_output(s))
    for t in project.tasks:
        tl = clean_line_for_output(t)
        for kw in ("jira", "confluence", "stakeholder", "anforder", "requirements", "workshop",
                   "test", "abnahme", "rollout", "dokument", "handbuch", "web", "legacy", "betrieb"):
            if kw in tl.lower():
                out.append(tl)
                break
    seen = set()
    res = []
    for s in out:
        k = s.lower()
        if not s or k in seen:
            continue
        seen.add(k)
        res.append(s)
    return res

def select_top_skill_lines(skill_lines: List[str], job: JobModel, *, limit: int = 6) -> List[str]:
    scored = []
    for i, ln in enumerate(skill_lines):
        if is_noise_line(ln):
            continue
        sc = score_text_against_job(ln, job)
        scored.append((sc, i, ln))
    scored.sort(key=lambda x: (-x[0], x[1]))
    top = [ln for sc, _, ln in scored if sc > 0][:limit]
    if not top:
        top = [clean_line_for_output(ln) for ln in skill_lines if not is_noise_line(ln)][:max(1, limit)]
    return top

def derive_name_from_summary(summary: str, default: str = "Die Beraterin") -> str:
    s = _norm(summary)
    m = re.match(r"^([A-ZÄÖÜ][A-Za-zÄÖÜäöüß\-]+)\s+([A-ZÄÖÜ][A-Za-zÄÖÜäöüß\-]+)", s)
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return default

def _job_context_phrase(job: JobModel) -> str:
    t = job.text_lc
    wants_legacy = any(x in t for x in ("legacy", "fat client", "fat-client", "fatclient", "ablösung", "abloesung"))
    wants_web = any(x in t for x in ("webanwendung", "web", "webentwicklung", "frontend", "backend"))
    if wants_legacy and wants_web:
        return "für die Ablösung einer Legacy-Fat-Client-Applikation durch eine Webanwendung"
    if wants_legacy:
        return "im Kontext der Ablösung einer Legacy-Applikation"
    if wants_web:
        return "für die Weiterentwicklung einer Webanwendung"
    return ""

def _filter_domain_noise(facet: str, job: JobModel) -> bool:
    f = facet.lower()
    if any(term in f for term in INSURANCE_TERMS) and not any(term in job.text_lc for term in INSURANCE_TERMS):
        return False
    return True

def build_header_text(name: str, facets: List[str], job: JobModel, *, max_chars: int = 510) -> str:
    """Build a customer-aligned, evidence-driven header.

    Goals:
    - Orient to the job intent (derived from the job text / tokens)
    - Use ONLY evidence facets (from setcard/langprofil extraction)
    - Never insert ellipses or cut words; always return clean sentences
    - No "Damit passt ..." framing; no repeated name in later sentences
    - Fill available space, but never exceed max_chars
    """

    cleaned = [clean_line_for_output(f) for f in facets if f and not is_noise_line(f)]
    cleaned = [f for f in cleaned if _filter_domain_noise(f, job)]

    # Rank facets against job (P0-like matches first)
    scored = [(score_text_against_job(f, job), i, f) for i, f in enumerate(cleaned)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    ranked = [f for sc, _, f in scored if sc > 0] or cleaned

    # Create short, readable facet phrases (no lists, no trailing punctuation)
    compact: List[str] = []
    for f in ranked:
        if not f:
            continue
        cut = re.split(r"\s*[;:/\|•]\s*|\s+inkl\.?\s+", f, maxsplit=1)[0]
        cut = cut.strip(" -–,.;:")
        cut = _norm(cut)
        if 18 <= len(cut) <= 70:
            compact.append(cut)
        if len(compact) >= 6:
            break

    ctx = _job_context_phrase(job)  # safe job-goal phrase

    # Evidence-backed "signals" (only if present in cleaned evidence)
    def has(key: str) -> bool:
        t = " ".join(cleaned).lower()
        if key == "requirements":
            return any(x in t for x in ("requirements", "anforder", "workshop", "user story", "backlog", "fachkonzept", "spezifikation", "use case"))
        if key == "project":
            return any(x in t for x in ("projekt", "pmo", "steuer", "plan", "report", "risiko", "termin", "meilenstein", "stakeholder", "koord"))
        if key == "test":
            return any(x in t for x in ("test", "abnahme", "uat", "qs", "qualität", "fehler"))
        if key == "doc":
            return any(x in t for x in ("doku", "dokument", "confluence", "handbuch", "betrieb", "übergabe", "uebergabe"))
        return False

    # Sentence 1: positioning with 1–2 strongest facets (no noun chains; keep it readable)
    if len(compact) >= 2:
        s1 = f"{name} verbindet {compact[0]} und {compact[1]} und sorgt so für klare Entscheidungen sowie eine planbare Umsetzung."
    elif len(compact) == 1:
        s1 = f"{name} bringt {compact[0]} in eine strukturierte Umsetzung und schafft Transparenz in der Zusammenarbeit."
    else:
        s1 = f"{name} strukturiert komplexe Vorhaben und sorgt für planbare Umsetzung, transparente Abstimmung und saubere Übergaben."

    # Sentence 2: job-aligned scope + concrete, evidence-backed emphases
    clauses: List[str] = []
    if has("requirements"):
        clauses.append("Anforderungsworkshops und Spezifikationen werden so aufbereitet, dass Umsetzungsschritte klar priorisiert sind")
    if has("project"):
        clauses.append("Abstimmungen mit Stakeholdern sowie Termin- und Maßnahmensteuerung machen Abhängigkeiten früh sichtbar")
    if has("test"):
        clauses.append("Tests und Abnahmen werden mit Blick auf Nachvollziehbarkeit und Qualität strukturiert begleitet")
    if has("doc"):
        clauses.append("Dokumentation und Übergabe in den Betrieb werden so vorbereitet, dass der Übergang reibungslos gelingt")

    # If we have no strong signals, still add a safe, job-aligned scope sentence.
    if not clauses:
        s2 = f"Für {ctx} werden Analyse, Priorisierung und Umsetzungsvorbereitung strukturiert begleitet."
    else:
        # Build a single fluent sentence. Avoid list style by limiting commas.
        # We start with the job context to anchor customer fit without claiming job was done before.
        s2 = f"Für {ctx} gilt: " + "; ".join(clauses) + "."

    header = _norm((s1 + " " + s2).strip())

    # Ensure we never exceed max_chars: drop lowest-priority clauses first
    if len(header) > max_chars:
        # Rebuild sentence 2 with fewer clauses
        if clauses:
            prio = clauses[:]  # already ordered by relevance
            while prio and len(header) > max_chars:
                prio.pop()  # drop last
                if prio:
                    s2 = f"Für {ctx} gilt: " + "; ".join(prio) + "."
                else:
                    s2 = f"Für {ctx} werden Analyse, Priorisierung und Umsetzungsvorbereitung strukturiert begleitet."
                header = _norm((s1 + " " + s2).strip())

    # Final trim at word boundary if still too long (never cut words, never add ellipses)
    if len(header) > max_chars:
        header = header[:max_chars].rstrip()
        header = header.rsplit(" ", 1)[0].rstrip(" ,;:") + "."

    return header

