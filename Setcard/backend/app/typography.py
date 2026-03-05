from __future__ import annotations

from pptx.util import Pt

# Section headings (normalized)
_SECTION_HEADINGS = {
    "ausbildung",
    "zertifikate",
    "kernkompetenzen",
    "projekte und rollen",
    "erfolge und aufgaben",
}

FONT_NAME = "Open Sans"

def _norm(s: str) -> str:
    return " ".join((s or "").replace("\n"," ").split()).strip().lower()

def _iter_shapes(shapes):
    for sh in shapes:
        yield sh
        sub = getattr(sh, "shapes", None)
        if sub is not None and sub is not shapes:
            for x in _iter_shapes(sub):
                yield x

def _desired_font_pt(shape) -> int:
    # Name line: Open Sans 14
    try:
        if (shape.name or "").startswith("profile_name"):
            return 14
        # Role/Bezeichnung under name: Open Sans 10
        if (shape.name or "").startswith("profile_role"):
            return 10
    except Exception:
        pass

    # Section heading shapes detected by their displayed text
    try:
        if getattr(shape, "has_text_frame", False):
            t = _norm(shape.text_frame.text)
            if t in _SECTION_HEADINGS:
                return 10
    except Exception:
        pass

    # Default body
    return 9

def _apply_textframe(tf, *, font_pt: int) -> None:
    size = Pt(int(font_pt))
    # Disable PowerPoint AutoFit so it won't reapply defaults on open
    try:
        tf.auto_size = None
    except Exception:
        pass

    for p in tf.paragraphs:
        # paragraph defaults
        try:
            p.font.name = FONT_NAME
        except Exception:
            pass
        try:
            p.font.size = size
        except Exception:
            pass

        # run-level enforcement (prevents Calibri fallback even when runs exist)
        for r in p.runs:
            try:
                r.font.name = FONT_NAME
            except Exception:
                pass
            try:
                r.font.size = size
            except Exception:
                pass

def enforce_typography(prs) -> None:
    """Enforce typography across the entire setcard.

    Rules:
    - Name (profile_name*): Open Sans 14pt
    - Role line (profile_role*): Open Sans 10pt
    - Section headings: Open Sans 10pt
    - Everything else: Open Sans 9pt
    """
    for slide in prs.slides:
        for shape in _iter_shapes(slide.shapes):
            # Normal text frames
            if getattr(shape, "has_text_frame", False):
                try:
                    _apply_textframe(shape.text_frame, font_pt=_desired_font_pt(shape))
                except Exception:
                    pass

            # Tables (defensive)
            if getattr(shape, "has_table", False):
                try:
                    pt = _desired_font_pt(shape)
                    for row in shape.table.rows:
                        for cell in row.cells:
                            _apply_textframe(cell.text_frame, font_pt=pt)
                except Exception:
                    pass
