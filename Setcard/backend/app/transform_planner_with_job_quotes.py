from __future__ import annotations

"""
transform_planner.py (v3 - job_quote evidence)

Creates a transformation plan for a setcard based on a job description.

This module does NOT apply changes. It only plans operations with evidence links.
A separate validator (transform_validator.py) must gate these operations.

Key requirement:
- Every non-keep operation MUST cite at least 1 relevant job quote ID (JQxxx) from job_struct.quotes
  in evidence.job_quote_ids. If no quote matches safely, use op='keep'.

Safety constraints:
- No hallucination: never invent facts, companies, years, tools, certifications, roles.
- from_ids must reference existing setcard IDs.
- Prefer reorder-only. Use rephrase only when it can be done without adding new info.
- Do NOT introduce job-specific nouns unless they already occur in the referenced source text.

This planner uses the OpenAI Responses API via requests.
"""

import json
import os
from typing import Any, Dict, List, Optional

import requests


def _system_rules() -> str:
    return (
        "You create a transformation plan for adapting a consultant setcard to a job description.\n"
        "Non-negotiable rules:\n"
        "- You must not invent facts, tools, certifications, roles, companies, years, or project details.\n"
        "- Every operation must reference existing setcard source IDs.\n"
        "- You may reorder existing items to improve fit.\n"
        "- You may rephrase ONLY if the meaning stays strictly within the referenced source text.\n"
        "- For rephrases, prefer synonym substitutions and word-order improvements using ONLY words already present in the source text.\n"
        "- Do NOT introduce job-specific nouns unless they already occur in the referenced source text.\n"
        "- You must never change project partners.\n"
        "- Evidence rules:\n"
        "  * evidence.setcard_ids must match from_ids exactly.\n"
        "  * For any op other than 'keep', evidence.job_quote_ids MUST include 1-3 quote IDs (JQxxx) that justify the change.\n"
        "  * If you cannot cite a relevant job quote for a change: use op='keep'.\n"
        "- Output must be valid JSON matching the provided JSON schema (strict).\n"
    )


def _plan_schema() -> Dict[str, Any]:
    return {
        "name": "transform_plan",
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "plan_version": {"type": "string"},
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "target": {"type": "string"},
                            "op": {"type": "string", "enum": ["keep", "reorder", "remove", "rephrase"]},
                            "from_ids": {"type": "array", "items": {"type": "string"}},
                            "to_text": {"type": "string"},
                            "evidence": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "setcard_ids": {"type": "array", "items": {"type": "string"}},
                                    "job_quote_ids": {"type": "array", "items": {"type": "string"}},
                                },
                                "required": ["setcard_ids", "job_quote_ids"],
                            },
                        },
                        "required": ["target", "op", "from_ids", "evidence"],
                    },
                },
            },
            "required": ["plan_version", "operations"],
        },
    }


def _api_headers() -> Dict[str, str]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY missing")
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _model_name() -> str:
    return (os.getenv("OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini").strip()


def _condense_job_struct(job_struct: Dict[str, Any]) -> Dict[str, Any]:
    """
    Keep prompt size stable: pass only terms + quotes (+ a short excerpt for context).
    """
    text = str(job_struct.get("text", "") or "")
    excerpt_len = int(os.getenv("JOB_TEXT_EXCERPT", "2000"))
    condensed = {
        "terms_top": job_struct.get("terms_top", []),
        "quotes": job_struct.get("quotes", []),
        "text_excerpt": text[:excerpt_len],
    }
    return condensed


def generate_transform_plan(
    setcard_struct: Dict[str, Any],
    job_struct: Dict[str, Any],
    targets: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if targets is None:
        targets = []

    job_small = _condense_job_struct(job_struct)

    payload = {
        "model": _model_name(),
        "input": [
            {"role": "system", "content": _system_rules()},
            {
                "role": "user",
                "content": (
                    "Create a transform plan.\n\n"
                    "Allowed targets:\n"
                    f"{json.dumps(targets, ensure_ascii=False)}\n\n"
                    "Setcard (structured):\n"
                    f"{json.dumps(setcard_struct, ensure_ascii=False)}\n\n"
                    "Job description (condensed with quote IDs):\n"
                    f"{json.dumps(job_small, ensure_ascii=False)}\n\n"
                    "Return JSON only."
                ),
            },
        ],
        "response_format": {"type": "json_schema", "json_schema": _plan_schema()},
    }

    url = "https://api.openai.com/v1/responses"
    timeout = int(os.getenv("OPENAI_TIMEOUT", "60"))
    resp = requests.post(url, headers=_api_headers(), data=json.dumps(payload), timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    out_text = ""
    for item in data.get("output", []):
        for c in item.get("content", []):
            if c.get("type") == "output_text":
                out_text += c.get("text", "")

    out_text = (out_text or "").strip()
    if not out_text:
        raise RuntimeError("Empty planner output")

    try:
        plan = json.loads(out_text)
    except Exception as e:
        raise RuntimeError(f"Planner output not valid JSON: {e}")

    return plan
