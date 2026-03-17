from __future__ import annotations
import re
from typing import Any
from state import WorkflowState, AuditEntry


EXAM_KEYWORDS = {
    "CAC": ["cac", "agatston", "calcium", "coronary", "lad", "lcx", "rca", "calcium_score", "total_score"],
    "IMT": ["imt", "intima", "carotid", "right_imt", "left_imt", "carotid_imt"],
    "PROSTATE": ["prostate", "volume", "psa", "prostate_volume", "length", "height", "width"],
    "BODY_FAT": ["body_fat", "vat", "sat", "visceral", "adipose", "vat_area", "sat_area"],
}


def _classify_input_type(raw_input: Any) -> str:
    """Classify input as dicom_sr, image, or text."""
    if isinstance(raw_input, bytes):
        # Check for DICOM magic bytes
        if len(raw_input) > 132 and raw_input[128:132] == b"DICM":
            return "dicom_sr"
        return "image"

    try:
        import numpy as np
        if isinstance(raw_input, np.ndarray):
            return "image"
    except ImportError:
        pass

    try:
        from PIL import Image
        if isinstance(raw_input, Image.Image):
            return "image"
    except ImportError:
        pass

    return "text"


def _classify_exam_type(raw_input: Any) -> str | None:
    """Classify exam type from input using keyword rules."""
    # Collect text to search
    search_text = ""

    if isinstance(raw_input, dict):
        search_text = " ".join(str(k).lower() + " " + str(v).lower() for k, v in raw_input.items())
    elif isinstance(raw_input, str):
        search_text = raw_input.lower()

    scores: dict[str, int] = {}
    for exam_type, keywords in EXAM_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in search_text)
        if score > 0:
            scores[exam_type] = score

    if not scores:
        return None

    return max(scores, key=lambda k: scores[k])


def router_node(state: WorkflowState) -> dict:
    """Route incoming request: classify input_type and exam_type."""
    raw_input = state.get("raw_input")

    input_type = state.get("input_type") or _classify_input_type(raw_input)
    exam_type = state.get("exam_type") or _classify_exam_type(raw_input)

    audit_entry: AuditEntry = {
        "node": "router",
        "action": "classify",
        "details": {"input_type": input_type, "exam_type": exam_type},
    }

    return {
        "input_type": input_type,
        "exam_type": exam_type,
        "audit_log": [audit_entry],
    }


def route_by_input_type(state: WorkflowState) -> str:
    return state["input_type"] or "text"


def route_by_exam_type(state: WorkflowState) -> str:
    exam = state.get("exam_type")
    if exam is None:
        return "cac_agent"
    return exam.lower() + "_agent"


def route_by_confidence(state: WorkflowState) -> str:
    confidence = state.get("confidence", "LOW")
    if confidence in ("HIGH", "MEDIUM"):
        return "HIGH_MEDIUM"
    return "LOW"
