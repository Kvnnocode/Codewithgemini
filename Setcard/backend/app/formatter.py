from __future__ import annotations

import os
import re
from typing import List, Tuple, Optional

from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement


# -----------------------------------------------------------------------------
# Formatting rules (deterministic; no LLM involved)
# -----------------------------------------------------------------------------

# Template-consistent bullet formatting for '>' lists
_BULLET_MARL = "171450"
_BULLET_INDENT = "-171450"
_BULLET_CHAR = ">"

# Section headers under Kernkompetenzen
_HEADERS = [
    "Branchenkenntnisse",
    "Fachliche Kompetenz",
    "Technische Kompetenz",
]

# Accept a few common misspellings/variants from LLM output
_HEADER_ALIASES = {
    "branchenkenntnisse": "Branchenkenntnisse",
    "fachliche kompetenz": "Fachliche Kompetenz",
    "fachliche kompetenzen": "Fachliche Kompetenz",
    "technische kompetenz": "Technische Kompetenz",
    "technische kompetenzen": "Technische Kompetenz",
}


def _debug_enabled() -> bool:
    return (os.getenv("SETCARD_DEBUG", "0") or "0").strip().lower() in ("1", "true", "yes", "y", "on")


def _dbg(*args) -> None:
    if _debug_enabled():
        print(*args)


def _norm(s: str) -> str:
    return " ".join((s or "").replace("\u00a0", " ").split()).strip().lower()


def _iter_shapes(shapes):
    """Yield all shapes including group children (if present)."""
    for sh in shapes:
        yield sh
        if getattr(sh, "shape_type", None) == 6 and getattr(sh, "shapes", None):  # GROUP (MSO_SHAPE_TYPE.GROUP)
            for ch in _iter_shapes(sh.shapes):
                yield ch


# -----------------------------------------------------------------------------
# Low-level XML helpers (python-pptx does not expose all of this nicely)
# -----------------------------------------------------------------------------

def _ensure_pPr(paragraph) -> OxmlElement:
    p = paragraph._p
    pPr = p.find(qn("a:pPr"))
    if pPr is None:
        pPr = OxmlElement("a:pPr")
        p.insert(0, pPr)
    return pPr


def _remove_children(parent: OxmlElement, child_tag_qn: str) -> None:
    for el in list(parent):
        if el.tag == qn(child_tag_qn):
            parent.remove(el)


def _set_bullet_none(paragraph) -> None:
    pPr = _ensure_pPr(paragraph)
    # remove any bullet-related children
    _remove_children(pPr, "a:buAutoNum")
    _remove_children(pPr, "a:buBlip")
    _remove_children(pPr, "a:buChar")
    _remove_children(pPr, "a:buFont")
    _remove_children(pPr, "a:buNone")
    buNone = OxmlElement("a:buNone")
    pPr.append(buNone)
    # keep existing marL/indent untouched for non-bullets


def _set_bullet_char(paragraph, char: str = _BULLET_CHAR) -> None:
    pPr = _ensure_pPr(paragraph)

    # Set indent/margin like template
    pPr.set("marL", _BULLET_MARL)
    pPr.set("indent", _BULLET_INDENT)

    # remove any bullet-related children
    _remove_children(pPr, "a:buAutoNum")
    _remove_children(pPr, "a:buBlip")
    _remove_children(pPr, "a:buNone")
    _remove_children(pPr, "a:buChar")
    _remove_children(pPr, "a:buFont")

    buFont = OxmlElement("a:buFont")
    buFont.set("typeface", "Open Sans")
    pPr.append(buFont)

    buChar = OxmlElement("a:buChar")
    buChar.set("char", char)
    pPr.append(buChar)


def _clear_paragraph_content(paragraph) -> None:
    p = paragraph._p
    # keep pPr, drop everything else (runs, breaks, etc.)
    for el in list(p):
        if el.tag != qn("a:pPr"):
            p.remove(el)


def _add_run_xml(paragraph, text: str, bold: Optional[bool]) -> None:
    p = paragraph._p
    r = OxmlElement("a:r")

    rPr = OxmlElement("a:rPr")
    rPr.set("lang", "de-DE")
    if bold is True:
        rPr.set("b", "1")
    elif bold is False:
        rPr.set("b", "0")
    r.append(rPr)

    t = OxmlElement("a:t")
    # IMPORTANT: keep text as-is, but no newlines (we use separate paragraphs)
    t.text = text or ""
    r.append(t)

    p.append(r)


def _set_paragraph_runs(paragraph, runs: List[Tuple[str, Optional[bool]]]) -> None:
    _clear_paragraph_content(paragraph)
    for text, bold in runs:
        if text is None:
            continue
        _add_run_xml(paragraph, text, bold)


def _rebuild_textframe(tf, specs: List[dict]) -> None:
    """
    specs items:
      - {"type": "blank"}
      - {"type": "header", "text": "..."}          -> bold
      - {"type": "plain", "text": "..."}           -> not bold
      - {"type": "bullet", "text": "..."}          -> bullet '>' and not bold
      - {"type": "mixed", "runs": [(text,bold),...] } -> no bullet, mixed bold
    """
    tf.clear()  # leaves exactly one empty paragraph
    if not specs:
        return

    # first paragraph already exists
    paragraphs = [tf.paragraphs[0]]
    while len(paragraphs) < len(specs):
        paragraphs.append(tf.add_paragraph())

    for p, spec in zip(paragraphs, specs):
        st = spec.get("type")
        if st == "blank":
            _set_bullet_none(p)
            _set_paragraph_runs(p, [("", False)])
            # In some renderers an empty run is fine; if not, this still produces a blank line.
            continue

        if st == "bullet":
            _set_bullet_char(p, _BULLET_CHAR)
            _set_paragraph_runs(p, [(spec.get("text", ""), False)])
            continue

        # non-bullet
        _set_bullet_none(p)

        if st == "header":
            _set_paragraph_runs(p, [(spec.get("text", ""), True)])
        elif st == "plain":
            _set_paragraph_runs(p, [(spec.get("text", ""), False)])
        elif st == "mixed":
            runs = spec.get("runs", [])
            _set_paragraph_runs(p, runs)
        else:
            # fallback
            _set_paragraph_runs(p, [(spec.get("text", ""), False)])


# -----------------------------------------------------------------------------
# Kernkompetenzen formatting (competence_%300)
# -----------------------------------------------------------------------------

_LINE_SPLIT_RE = re.compile(r"[\r\n\u000b]+")


def _extract_lines_from_textframe(tf) -> List[str]:
    lines: List[str] = []
    for p in tf.paragraphs:
        txt = (p.text or "").replace("\u00a0", " ").strip()
        if not txt:
            continue
        for part in _LINE_SPLIT_RE.split(txt):
            part = (part or "").strip()
            if not part:
                continue
            # strip leading bullet markers that may be part of LLM output
            part = part.lstrip(">").strip()
            lines.append(part)
    return lines


def _split_into_sections(lines: List[str]) -> dict:
    sections = {h: [] for h in _HEADERS}
    current = None
    found_any = False

    for raw in lines:
        key = _HEADER_ALIASES.get(_norm(raw))
        if key:
            current = key
            found_any = True
            continue
        if current is None:
            # If headers are missing, do not guess aggressively.
            continue
        sections[current].append(raw)

    if not found_any:
        return {}

    # dedupe while preserving order
    for h in _HEADERS:
        seen = set()
        out = []
        for it in sections[h]:
            n = _norm(it)
            if not n or n in seen:
                continue
            seen.add(n)
            out.append(it)
        sections[h] = out
    return sections


def _format_competence_shape(shape) -> None:
    tf = shape.text_frame
    lines = _extract_lines_from_textframe(tf)
    sections = _split_into_sections(lines)
    if not sections:
        _dbg("DEBUG_FORMATTER_COMPETENCE_SKIP= no_headers_found")
        return

    specs: List[dict] = []
    for i, header in enumerate(_HEADERS):
        if i > 0:
            # Required blank line before 2nd + 3rd header
            specs.append({"type": "blank"})
        specs.append({"type": "header", "text": header})
        for item in sections.get(header, []) or []:
            specs.append({"type": "bullet", "text": item})

    _rebuild_textframe(tf, specs)


# -----------------------------------------------------------------------------
# Projekte & Rollen formatting (project_roles_*_%200)
# -----------------------------------------------------------------------------

_ROLE_RE = re.compile(r"^rolle\s*:?\s*$", re.IGNORECASE)


def _find_first_nonempty_paragraph(tf, start: int = 0, end: Optional[int] = None) -> Optional[int]:
    end = len(tf.paragraphs) if end is None else end
    for i in range(start, min(end, len(tf.paragraphs))):
        if (tf.paragraphs[i].text or "").strip():
            return i
    return None


def _format_project_roles_shape(shape) -> None:
    tf = shape.text_frame
    pars = tf.paragraphs

    if not pars:
        return

    # Identify "Rolle:" paragraph
    role_idx = None
    for i, p in enumerate(pars):
        if _ROLE_RE.match((p.text or "").strip()):
            role_idx = i
            break

    # Partner + (optional) description are before Rolle:
    pre_end = role_idx if role_idx is not None else len(pars)
    p0_idx = _find_first_nonempty_paragraph(tf, 0, pre_end)
    if p0_idx is None:
        _dbg("DEBUG_FORMATTER_PROJECT_ROLES_SKIP= no_partner_found", shape.name)
        return

    p0 = pars[p0_idx]
    partner_text = (p0.runs[0].text if p0.runs else p0.text).strip()
    # Determine whether description is on same paragraph via runs (like project_roles_2 in master)
    same_line_desc = False
    desc_text = ""

    if len(p0.runs) >= 2:
        rest = "".join(r.text for r in p0.runs[1:]).strip()
        if rest:
            same_line_desc = True
            desc_text = rest

    if not same_line_desc:
        # look for first non-empty paragraph after partner, before role line, as description
        desc_idx = _find_first_nonempty_paragraph(tf, p0_idx + 1, pre_end)
        if desc_idx is not None:
            desc_text = (pars[desc_idx].text or "").strip()

    # Roles are paragraphs after Rolle:
    role_lines: List[str] = []
    if role_idx is not None:
        for p in pars[role_idx + 1 :]:
            t = (p.text or "").strip()
            if not t:
                continue
            t = t.lstrip(">").strip()
            role_lines.append(t)

    # If no Rolle: found, best-effort fallback: everything after partner/desc
    if role_idx is None:
        start_idx = p0_idx + 1
        if desc_text:
            # if desc came from paragraph after partner, start after it
            # we don't track exact index in this branch; just keep all remaining non-empty as role lines
            pass
        for p in pars[start_idx:]:
            t = (p.text or "").strip()
            if not t:
                continue
            if _ROLE_RE.match(t):
                continue
            t = t.lstrip(">").strip()
            role_lines.append(t)

    # Dedupe role lines
    seen = set()
    cleaned_roles = []
    for rl in role_lines:
        n = _norm(rl)
        if not n or n in seen:
            continue
        seen.add(n)
        cleaned_roles.append(rl)
    role_lines = cleaned_roles

    specs: List[dict] = []

    if same_line_desc:
        # Keep "wie im Master": partner and description in the same paragraph, but different bold
        # Ensure there is exactly one space between partner and description (partner run often already ends with space)
        partner_run = partner_text
        if partner_run and not partner_run.endswith(" "):
            partner_run += " "
        specs.append({"type": "mixed", "runs": [(partner_run, True), (desc_text, False)]})
    else:
        specs.append({"type": "header", "text": partner_text})
        if desc_text:
            specs.append({"type": "plain", "text": desc_text})

    # blank line before Rolle:
    specs.append({"type": "blank"})
    specs.append({"type": "header", "text": "Rolle:"})

    # roles as bullets (not bold)
    for rl in role_lines:
        specs.append({"type": "bullet", "text": rl})

    _rebuild_textframe(tf, specs)


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------

def enforce_formatting(prs) -> None:
    """Deterministic formatting guardrails:
    - Kernkompetenzen headers bold + blank line before 2nd and 3rd header
    - Kernkompetenzen items use '>' bullet char, non-bold
    - Projekte und Rollen: partner bold; description plain; blank line; 'Rolle:' bold once; roles as '>' bullets
    """
    for slide in prs.slides:
        for shape in _iter_shapes(slide.shapes):
            if not getattr(shape, "has_text_frame", False):
                continue
            name = (shape.name or "")
            if name.startswith("competence_"):
                try:
                    _format_competence_shape(shape)
                except Exception as e:
                    _dbg("DEBUG_FORMATTER_COMPETENCE_ERROR=", name, type(e).__name__, str(e))
            elif name.startswith("project_roles_"):
                try:
                    _format_project_roles_shape(shape)
                except Exception as e:
                    _dbg("DEBUG_FORMATTER_PROJECT_ROLES_ERROR=", name, type(e).__name__, str(e))

    _dbg("DEBUG_FORMATTER_ENFORCED= True")
