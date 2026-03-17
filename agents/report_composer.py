from __future__ import annotations
import os
from pathlib import Path
from typing import Any
from state import WorkflowState, AuditEntry

OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1:8b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

SYSTEM_PROMPT = """You are a radiology AI assistant.
Generate a structured radiology report draft based on the provided quantitative imaging results.

Rules:
1. Do NOT generate or modify any numeric values. Use only the provided numbers.
2. Flag any findings that require clinical judgment.
3. Follow the provided template format.
4. Use standard medical terminology."""

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"


def _load_template(style: str) -> str:
    template_path = TEMPLATES_DIR / f"{style}_style.md"
    if template_path.exists():
        return template_path.read_text(encoding="utf-8")
    return ""


def build_prompt(specialist_result: dict, exam_type: str, style: str, confidence: str) -> str:
    template = _load_template(style)
    review_notice = "\n\n[REVIEW REQUIRED] Medium confidence result. Radiologist review is recommended." if confidence == "MEDIUM" else ""

    return f"""Generate a radiology report draft based on the following quantitative results.

Exam type: {exam_type}
Confidence: {confidence}
Report style: {style}

Results:
{specialist_result}

Template format guide:
{template}

Write the report now.{review_notice}"""


def report_composer_node(state: WorkflowState) -> dict:
    """Generate radiology report draft using local Ollama model."""
    import ollama

    specialist_result = state.get("specialist_result", {})
    exam_type = state.get("exam_type", "")
    style = state.get("reporting_style", "hospital")
    confidence = state.get("confidence", "HIGH")

    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_prompt(specialist_result, exam_type, style, confidence)},
            ],
        )
        draft_report = response["message"]["content"]

        if confidence == "MEDIUM":
            draft_report += "\n\n[REVIEW REQUIRED] Medium confidence result. Radiologist review is recommended."

    except Exception as exc:
        draft_report = f"[Report generation error] {exc}"

    audit_entry: AuditEntry = {
        "node": "report_composer",
        "action": "generate",
        "details": {
            "model": OLLAMA_MODEL,
            "style": style,
            "confidence": confidence,
            "draft_length": len(draft_report),
        },
    }

    return {
        "draft_report": draft_report,
        "audit_log": [audit_entry],
    }


def human_review_gate_node(state: WorkflowState) -> dict:
    """Placeholder node for LOW confidence cases requiring human review."""
    audit_entry: AuditEntry = {
        "node": "human_review_gate",
        "action": "flag",
        "details": {
            "reason": "LOW confidence — requires human radiologist review before report generation",
            "confidence": state.get("confidence"),
        },
    }

    return {
        "draft_report": "[HUMAN REVIEW REQUIRED] Low confidence — radiologist review required before report generation.",
        "audit_log": [audit_entry],
    }
