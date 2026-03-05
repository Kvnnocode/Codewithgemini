from __future__ import annotations

"""
Parse adesso Langprofil (.docx) project blocks without external dependencies.

DOCX = ZIP; we read word/document.xml and parse table rows. Each project is typically a 2-column table row:
- left cell: date range / roles (often)
- right cell: contains headings like "Projektbeschreibung", "Eigene Aufgaben im Projekt", "Eingesetzte Skills"

We return a list of projects with:
- title
- description (1-3 lines)
- tasks (list[str])
- skills (list[str])
- meta (left cell lines)

This parser is deterministic and does NOT infer missing information.
"""

import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

WS_RE = re.compile(r"\s+")
DATEISH_RE = re.compile(r"^(seit\s+\d{1,2}/\d{4}|\d{1,2}/\d{4}\s*[-–]\s*\d{1,2}/\d{4})$", re.IGNORECASE)

HEADINGS = {
    "projektbeschreibung",
    "projektkurzbeschreibung",
    "eigene aufgaben im projekt",
    "eigene aufgabe im projekt",
    "eigene aufgabe",
    "eingesetzte skills",
}

def _norm(s: str) -> str:
    return WS_RE.sub(" ", (s or "").replace("\u00a0", " ").strip())

def _dedupe_keep_order(lines: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for ln in lines:
        ln = _norm(ln)
        if not ln:
            continue
        if ln in seen:
            continue
        seen.add(ln)
        out.append(ln)
    return out

def _read_document_xml(docx_path: str) -> str:
    with zipfile.ZipFile(docx_path, "r") as z:
        return z.read("word/document.xml").decode("utf-8", errors="replace")

def _cell_lines(tc) -> List[str]:
    lines: List[str] = []
    for p in tc.findall(".//w:p", NS):
        texts = [t.text for t in p.findall(".//w:t", NS) if t.text]
        line = _norm("".join(texts))
        if line:
            lines.append(line)
    return lines

def _extract_table_rows(doc_xml: str) -> List[Tuple[List[str], List[str]]]:
    root = ET.fromstring(doc_xml)
    rows: List[Tuple[List[str], List[str]]] = []
    for tbl in root.findall(".//w:tbl", NS):
        for tr in tbl.findall(".//w:tr", NS):
            tcs = tr.findall("./w:tc", NS)
            if not tcs:
                continue
            left = _cell_lines(tcs[0]) if len(tcs) >= 1 else []
            right = _cell_lines(tcs[1]) if len(tcs) >= 2 else []
            rows.append((left, right))
    return rows

def _looks_like_project(left: List[str], right: List[str]) -> bool:
    if not right:
        return False
    low = {_norm(x).lower() for x in right}
    if any(h in low for h in HEADINGS):
        return True
    if left and DATEISH_RE.match(_norm(left[0])):
        return len(right) >= 6
    return False

def _slice_section(lines: List[str], start_key: str, end_keys: Tuple[str, ...]) -> List[str]:
    start_l = start_key.lower()
    end_l = {k.lower() for k in end_keys}
    idx = None
    for i, ln in enumerate(lines):
        if _norm(ln).lower() == start_l:
            idx = i
            break
    if idx is None:
        return []
    out: List[str] = []
    for ln in lines[idx+1:]:
        t = _norm(ln)
        if not t:
            continue
        tl = t.lower()
        if tl in end_l:
            break
        if tl in HEADINGS:
            continue
        out.append(t)
    return out

@dataclass(frozen=True)
class LangprofilProject:
    pid: str
    title: str
    left_meta: List[str]
    description: List[str]
    tasks: List[str]
    skills: List[str]

def parse_langprofil_projects(docx_path: str, *, max_projects: int = 50) -> List[LangprofilProject]:
    doc_xml = _read_document_xml(docx_path)
    rows = _extract_table_rows(doc_xml)

    projects: List[LangprofilProject] = []
    pcount = 0

    for left, right in rows:
        left = _dedupe_keep_order(left)
        right = _dedupe_keep_order(right)
        if not _looks_like_project(left, right):
            continue

        # Title: first non-heading line
        title = ""
        for ln in right:
            if _norm(ln).lower() in HEADINGS:
                continue
            title = ln
            break
        if not title:
            title = "Projekt"

        desc = _slice_section(
            right, "Projektbeschreibung",
            ("Projektkurzbeschreibung", "Eigene Aufgaben im Projekt", "Eigene Aufgabe", "Eingesetzte Skills")
        )
        if not desc:
            desc = _slice_section(
                right, "Projektkurzbeschreibung",
                ("Projektbeschreibung", "Eigene Aufgaben im Projekt", "Eigene Aufgabe", "Eingesetzte Skills")
            )
        desc = [d for d in desc if d and len(d) <= 240][:3]

        tasks = _slice_section(
            right, "Eigene Aufgaben im Projekt",
            ("Projektbeschreibung", "Projektkurzbeschreibung", "Eingesetzte Skills")
        )
        if not tasks:
            tasks = _slice_section(
                right, "Eigene Aufgabe",
                ("Projektbeschreibung", "Projektkurzbeschreibung", "Eingesetzte Skills")
            )
        tasks = [t for t in tasks if t and len(t) <= 260]

        skills = _slice_section(
            right, "Eingesetzte Skills",
            ("Projektbeschreibung", "Projektkurzbeschreibung", "Eigene Aufgaben im Projekt", "Eigene Aufgabe")
        )
        skills = [s for s in skills if s and len(s) <= 160]

        pcount += 1
        pid = f"LP{pcount:02d}"
        projects.append(LangprofilProject(pid=pid, title=title, left_meta=left, description=desc, tasks=tasks, skills=skills))
        if len(projects) >= max_projects:
            break

    return projects
