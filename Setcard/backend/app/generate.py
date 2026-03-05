from __future__ import annotations

import os
import re
from typing import Dict, Tuple, Any

from pptx import Presentation

from .pdf_utils import extract_pdf_text
from .pptx_utils import (
    load_presentation,
    find_key_shapes,
    get_shape_text,
    set_shape_text,
    set_shape_text_with_bullets,
    set_shape_text_with_headings_and_bullets,
)
from .typography import enforce_typography
from .header_llm import generate_header
from .langprofil_docx import read_docx_text, pick_relevant_evidence_lines

from .align import generate_replacements  # offline reorder-only baseline
from .offline_aligner import extract_job_terms

from .setcard_model import build_structured_setcard
from .transform_planner import generate_transform_plan
from .transform_validator import validate_transform_plan, ValidationError
from .transform_applier import apply_transform_plan


DEFAULT_MIN_FONT_PT = 9
DEFAULT_MAX_FIT_ITERS = 10


def _env_int(name: str, default: int) -> int:
    v = os.getenv(name)
    if v is None:
        return default
    try:
        return int(str(v).strip())
    except Exception:
        return default


MIN_FONT_PT = _env_int("MIN_FONT_PT", DEFAULT_MIN_FONT_PT)
MAX_FIT_ITERS = _env_int("MAX_FIT_ITERS", DEFAULT_MAX_FIT_ITERS)


def extract_pptx_text_from_prs(prs: Presentation, max_chars: int = 60000) -> str:
    parts = []
    for slide in prs.slides:
        for shp in slide.shapes:
            if getattr(shp, "has_text_frame", False):
                t = (shp.text_frame.text or "").strip()
                if t:
                    parts.append(t)
            if sum(len(p) for p in parts) >= max_chars:
                break
    return "\n\n".join(parts)[:max_chars]


def build_profile_blocks(prs: Presentation) -> Tuple[Dict[str, str], Dict[str, Any]]:
    refs = find_key_shapes(prs)
    blocks: Dict[str, str] = {}
    ref_objects: Dict[str, Any] = {}
    for key, ref in refs.items():
        blocks[key] = get_shape_text(prs, ref)
        ref_objects[key] = ref

    if not blocks:
        blocks["summary"] = extract_pptx_text_from_prs(prs)[:360]
        ref_objects["summary"] = None
    return blocks, ref_objects


def _split_lines(s: str) -> list[str]:
    if not s:
        return []
    s = s.replace("\x0b", "\n")
    return [ln.strip() for ln in s.splitlines()]


def _shrink_summary(text: str) -> str:
    t = (text or "").strip()
    if len(t) <= 320:
        return t
    cut = max(220, int(len(t) * 0.85))
    t2 = t[:cut].rstrip()
    # try to end at punctuation
    last = None
    for mm in re.finditer(r"[.!?]\s", t2):
        last = mm.end()
    if last and last > 180:
        t2 = t2[:last].rstrip()
    return t2.strip()


def _shrink_list_drop_last(text: str) -> str:
    lines = [ln for ln in _split_lines(text) if ln]
    if len(lines) <= 1:
        return "\n".join(lines).strip()
    return "\n".join(lines[:-1]).strip()


def _parse_skills(text: str) -> tuple[list[str], dict[str, list[str]]]:
    headings = ["Branchenkenntnisse", "Fachliche Kompetenz", "Technische Kompetenz"]
    lines = [ln for ln in _split_lines(text) if ln]
    present = [h for h in headings if h in lines]
    if not present:
        return [], {"": lines}

    buckets = {h: [] for h in present}
    current = None
    for ln in lines:
        if ln in buckets:
            current = ln
            continue
        if current is None:
            continue
        buckets[current].append(ln)
    return present, buckets


def _rebuild_skills(headings: list[str], buckets: dict[str, list[str]]) -> str:
    if not headings:
        return "\n".join(buckets.get("", [])).strip()
    out: list[str] = []
    for h in headings:
        out.append(h)
        out.extend(buckets.get(h, []))
    return "\n".join(out).strip()


def _shrink_skills(text: str) -> str:
    headings, buckets = _parse_skills(text)
    if not headings:
        return _shrink_list_drop_last(text)

    removal_order = [h for h in ["Technische Kompetenz", "Branchenkenntnisse", "Fachliche Kompetenz"] if h in buckets]
    for h in removal_order:
        items = buckets.get(h, [])
        if len(items) > 1:
            buckets[h] = items[:-1]
            break

    return _rebuild_skills(headings, buckets)


def _get_shape(prs: Presentation, ref) -> object:
    slide = prs.slides[ref.slide_index]
    return slide.shapes[ref.shape_index]


def _get_template_font(shp) -> tuple[str, int]:
    tf = shp.text_frame
    for p in tf.paragraphs:
        for r in p.runs:
            if (r.text or "").strip():
                fam = r.font.name or "Calibri"
                if r.font.size is not None:
                    return fam, int(round(r.font.size.pt))
                return fam, 14
    return "Calibri", 14


def _min_font_size_pt(shp) -> int:
    tf = shp.text_frame
    sizes = []
    for p in tf.paragraphs:
        for r in p.runs:
            if r.font.size is not None:
                sizes.append(int(round(r.font.size.pt)))
    return min(sizes) if sizes else 999


def _fit_or_shrink(prs: Presentation, ref, key: str, text: str, apply_fn) -> str:
    shp = _get_shape(prs, ref)
    if not getattr(shp, "has_text_frame", False):
        return text

    min_pt = MIN_FONT_PT
    font_family, max_pt = _get_template_font(shp)
    max_pt = max(min_pt, min(max_pt, 24))

    current = (text or "").strip()

    for _ in range(MAX_FIT_ITERS):
        apply_fn(current)

        try:
            shp.text_frame.fit_text(font_family=font_family, max_size=max_pt)
        except Exception:
            # If no reliable metrics, keep what we have (we still do conservative shrinking below).
            pass

        if _min_font_size_pt(shp) >= min_pt:
            return current

        # needs shrink (no rephrase, only delete)
        if key == "summary":
            current = _shrink_summary(current)
        elif key == "skills":
            current = _shrink_skills(current)
        elif key.startswith("achievements"):
            current = _shrink_list_drop_last(current)
        elif key.startswith("projects"):
            lines = _split_lines(current)
            for i, ln in enumerate(lines):
                if ln.lower().startswith("rolle"):
                    for j in range(i + 1, len(lines)):
                        if lines[j].strip():
                            roles = [r.strip() for r in lines[j].split(",") if r.strip()]
                            if len(roles) > 1:
                                roles = roles[:-1]
                                lines[j] = ", ".join(roles)
                                current = "\n".join(lines).strip()
                            break
                    break
            else:
                current = _shrink_summary(current)
        else:
            current = _shrink_summary(current)

        if not current.strip():
            orig_lines = [ln for ln in _split_lines(text) if ln]
            current = orig_lines[0] if orig_lines else ""

    return current


def _build_job_struct(job_text: str) -> Dict[str, Any]:
    """
    Minimal, robust job structure.
    We keep the raw text + extracted keyword terms for prioritization.
    """
    terms = extract_job_terms(job_text)
    return {"text": job_text, "terms": terms}


def _build_default_targets(profile_blocks: Dict[str, str]) -> list[str]:
    targets = ["header.summary", "education", "certificates"]

    # skills section targets
    skills_text = (profile_blocks.get("skills") or "").strip()
    if "Branchenkenntnisse" in skills_text or "Fachliche Kompetenz" in skills_text or "Technische Kompetenz" in skills_text:
        targets += ["skills.branche", "skills.fachlich", "skills.technisch"]
    else:
        targets += ["skills.all"]

    # right side rows
    for k in profile_blocks.keys():
        m = re.match(r"^(projects|achievements)_(\d+)$", k)
        if not m:
            continue
        n = int(m.group(2))
        targets.append(f"projects.{n}.roles")
        targets.append(f"achievements.{n}")

    return sorted(set(targets))


def _try_llm_plan(profile_blocks: Dict[str, str], job_text: str) -> Dict[str, str] | None:
    """
    Returns updated profile_blocks if a validated plan exists, else None.
    """
    # Build structured setcard with IDs
    setcard_struct, index, meta = build_structured_setcard(profile_blocks)
    job_struct = _build_job_struct(job_text)
    targets = _build_default_targets(profile_blocks)

    # Create plan
    plan = generate_transform_plan(setcard_struct, job_struct, targets=targets)

    # Validate plan (hard gate)
    validated = validate_transform_plan(plan, index)

    # Apply to profile blocks
    updated = apply_transform_plan(profile_blocks, validated, index, meta)

    return updated


def generate_setcard(profile_pptx_path: str, job_pdf_path: str, output_path: str, langprofil_docx_path: str | None = None) -> None:
    prs = load_presentation(profile_pptx_path)
    job_text = extract_pdf_text(job_pdf_path)

    profile_blocks, refs = build_profile_blocks(prs)

    mode = (os.getenv("ALIGN_MODE", "offline") or "offline").strip().lower()

    # Baseline (deterministic, reorder-only)
    # This never changes summary/education/certificates and never adds new lines.
    replacements = generate_replacements(profile_blocks, job_text)


    # --- Header (Summary) enhancement: job-oriented, evidence-only ---
    # Default pipeline is reorder-only. We optionally replace the header with a rewritten,
    # job-aligned pitch that uses ONLY evidence from existing setcard + optional langprofil.
    try:
        want_header = (os.getenv("HEADER_MODE", "openai") or "openai").strip().lower()  # off|openai
        max_chars = int(os.getenv("HEADER_MAX_CHARS", "560") or "560")
        if want_header != "off":
            # Build curated evidence: keep it small to avoid fragment soup.
            job_terms = extract_job_terms(job_text, top_n=24)

            evidence_lines: list[str] = []
            # From existing setcard blocks
            for k in ("summary", "tasks", "achievements", "roles", "skills"):
                txt = (profile_blocks.get(k) or "").strip()
                if not txt:
                    continue
                for ln in _split_lines(txt):
                    if ln and len(ln) >= 6:
                        evidence_lines.append(ln)

            # From langprofil if provided
            if langprofil_docx_path:
                try:
                    lp_text = read_docx_text(langprofil_docx_path)
                    lp_lines = pick_relevant_evidence_lines(text=lp_text, job_terms=job_terms, max_lines=28)
                    evidence_lines.extend(lp_lines)
                except Exception:
                    pass

            # De-dupe while preserving order
            seen = set()
            curated: list[str] = []
            for ln in evidence_lines:
                key = re.sub(r"\s+", " ", ln.lower()).strip()
                if not key or key in seen:
                    continue
                seen.add(key)
                curated.append(ln)
                if len(curated) >= 40:
                    break

            evidence_text = "\n".join(curated)
            # keep prompt small
            evidence_text = evidence_text[:2600]

            # Determine person name from the profile (first line of summary often contains it; fallback env)
            person_name = (os.getenv("PROFILE_NAME", "") or "").strip()
            if not person_name:
                # Try to infer from first line of summary: take first 2 words if title-cased
                first = (_split_lines(profile_blocks.get("summary") or "")[:1] or [""])[0]
                m = re.match(r"^([A-ZÄÖÜ][^\s]+\s+[A-ZÄÖÜ][^\s]+)", first.strip())
                if m:
                    person_name = m.group(1).strip()
            if not person_name:
                # last resort: keep whatever is in the pptx title line (still better than empty)
                person_name = "Die Beraterin"

            cand = generate_header(
                name=person_name,
                job_text=job_text or "",
                evidence_text=evidence_text or "",
                max_chars=max_chars,
            )
            if cand:
                c = cand.strip()
                # hard sanity: no digits / no ellipses / must start with name if name is real
                if (not re.search(r"\d", c)) and ("..." not in c) and ("…" not in c) and (len(c) <= max_chars):
                    if person_name != "Die Beraterin" and person_name.lower() in c.lower():
                        replacements["summary"] = c
    except Exception:
        pass

    # Optional: advanced pipeline with evidence-linked transform plan
    # Fallback to baseline on any error or missing key.
    if mode in ("hybrid", "openai"):
        try:
            updated_blocks = _try_llm_plan(profile_blocks, job_text)
            if updated_blocks:
                # Convert updated blocks -> replacements by key
                for k, v in updated_blocks.items():
                    replacements[k] = v
        except Exception:
            # any failure -> keep baseline replacements
            pass

    # Apply replacements (only for keys we have a ref for)
    for key, ref in refs.items():
        if ref is None:
            continue

        new_text = replacements.get(key, profile_blocks.get(key, ""))

        if key.startswith("achievements"):
            def apply_fn(txt: str, _ref=ref):
                set_shape_text_with_bullets(prs, _ref, txt, bullet_char=">")

            final_text = _fit_or_shrink(prs, ref, key, new_text, apply_fn)
            replacements[key] = final_text

        elif key == "skills":
            def apply_fn(txt: str, _ref=ref):
                set_shape_text_with_headings_and_bullets(prs, _ref, txt, bullet_char=">")

            final_text = _fit_or_shrink(prs, ref, key, new_text, apply_fn)
            replacements[key] = final_text

        else:
            def apply_fn(txt: str, _ref=ref):
                set_shape_text(prs, _ref, txt)

            final_text = _fit_or_shrink(prs, ref, key, new_text, apply_fn)
            replacements[key] = final_text

    prs.save(output_path)