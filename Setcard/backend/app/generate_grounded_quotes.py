from __future__ import annotations

import os
import re
from typing import Dict, Tuple, Any, List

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

from .align import generate_replacements  # offline reorder-only baseline
from .offline_aligner import extract_job_terms
from .job_quote_extractor import extract_job_quotes

from .setcard_model import build_structured_setcard
from .transform_planner import generate_transform_plan
from .transform_validator import validate_transform_plan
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
            pass

        if _min_font_size_pt(shp) >= min_pt:
            return current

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
    top_terms, all_terms = extract_job_terms(job_text)
    quotes = extract_job_quotes(job_text, max_quotes=int(os.getenv("JOB_MAX_QUOTES", "18")))
    return {
        "text": job_text,
        "terms_top": top_terms,
        "terms_all": sorted(list(all_terms)),
        "quotes": quotes,
    }


def _build_default_targets(profile_blocks: Dict[str, str]) -> list[str]:
    targets = ["header.summary", "education", "certificates"]

    skills_text = (profile_blocks.get("skills") or "").strip()
    if "Branchenkenntnisse" in skills_text or "Fachliche Kompetenz" in skills_text or "Technische Kompetenz" in skills_text:
        targets += ["skills.branche", "skills.fachlich", "skills.technisch"]
    else:
        targets += ["skills.all"]

    for k in profile_blocks.keys():
        m = re.match(r"^(projects|achievements)_(\d+)$", k)
        if not m:
            continue
        n = int(m.group(2))
        targets.append(f"projects.{n}.roles")
        targets.append(f"achievements.{n}")

    return sorted(set(targets))


def _ground_ops_to_real_quotes(validated_plan: Dict[str, Any], allowed_quote_ids: set[str]) -> Dict[str, Any]:
    """
    Safety belt:
    - The planner could cite non-existent JQ ids (format-valid but not extracted).
    - If an operation cites unknown quote IDs, downgrade it to keep.
    """
    ops: List[Dict[str, Any]] = list(validated_plan.get("operations", []) or [])
    grounded: List[Dict[str, Any]] = []
    for op in ops:
        op_type = op.get("op", "keep")
        evidence = op.get("evidence", {}) or {}
        jq = evidence.get("job_quote_ids", []) or []
        jq_ok = all(isinstance(x, str) and x in allowed_quote_ids for x in jq)

        if op_type != "keep" and (not jq or not jq_ok):
            # downgrade to keep
            op2 = {
                "target": op.get("target", ""),
                "op": "keep",
                "from_ids": op.get("from_ids", []) or [],
                "evidence": {"setcard_ids": (op.get("from_ids", []) or []), "job_quote_ids": []},
            }
            grounded.append(op2)
            continue

        if op_type == "keep" and jq and not jq_ok:
            op["evidence"]["job_quote_ids"] = []

        grounded.append(op)

    out = dict(validated_plan)
    out["operations"] = grounded
    return out


def _try_llm_plan(profile_blocks: Dict[str, str], job_text: str) -> Dict[str, str] | None:
    setcard_struct, index, meta = build_structured_setcard(profile_blocks)
    job_struct = _build_job_struct(job_text)
    targets = _build_default_targets(profile_blocks)

    plan = generate_transform_plan(setcard_struct, job_struct, targets=targets)

    validated = validate_transform_plan(plan, index)

    allowed = {q.get("id") for q in (job_struct.get("quotes", []) or []) if isinstance(q, dict) and q.get("id")}
    validated = _ground_ops_to_real_quotes(validated, allowed_quote_ids=set(allowed))

    updated = apply_transform_plan(profile_blocks, validated, index, meta)

    return updated


def generate_setcard(profile_pptx_path: str, job_pdf_path: str, output_path: str) -> None:
    prs = load_presentation(profile_pptx_path)
    job_text = extract_pdf_text(job_pdf_path)

    profile_blocks, refs = build_profile_blocks(prs)

    mode = (os.getenv("ALIGN_MODE", "offline") or "offline").strip().lower()

    replacements = generate_replacements(profile_blocks, job_text)

    if mode in ("hybrid", "openai"):
        try:
            updated_blocks = _try_llm_plan(profile_blocks, job_text)
            if updated_blocks:
                for k, v in updated_blocks.items():
                    replacements[k] = v
        except Exception:
            pass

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
