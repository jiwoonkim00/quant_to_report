from __future__ import annotations
import json
import os
from typing import Any
from state import WorkflowState, AuditEntry, IMTResult

_GUIDELINES_PATH = os.path.join(os.path.dirname(__file__), "../../guidelines/imt_guidelines.json")


def _load_guidelines() -> dict:
    with open(_GUIDELINES_PATH) as f:
        return json.load(f)


def _resolve_confidence(hints: list[str]) -> str:
    if "LOW" in hints:
        return "LOW"
    if "MEDIUM" in hints:
        return "MEDIUM"
    return "HIGH"


def _get_risk_category(mean_imt: float, guidelines: dict) -> str:
    for cat in guidelines["risk_categories"]:
        if mean_imt <= cat["max"]:
            return cat["category"]
    return "Abnormal"


def imt_agent_node(state: WorkflowState) -> dict:
    """Classify IMT risk based on bilateral measurements."""
    extracted = state.get("extracted_values", {})
    guidelines = _load_guidelines()
    confidence_hints: list[str] = []
    warnings: list[str] = []

    def safe_float(key: str) -> float | None:
        val = extracted.get(key)
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    right_imt = safe_float("right_imt")
    left_imt = safe_float("left_imt")
    provided_mean = safe_float("imt_mean")

    # Only one side → LOW
    if (right_imt is None) != (left_imt is None):
        confidence_hints.append("LOW")
        warnings.append("Only one IMT side provided; bilateral measurement required")

    # Compute mean
    imt_mean: float | None = None
    if right_imt is not None and left_imt is not None:
        imt_mean = (right_imt + left_imt) / 2.0
    elif right_imt is not None:
        imt_mean = right_imt
    elif left_imt is not None:
        imt_mean = left_imt

    # Validate provided mean
    if provided_mean is not None and imt_mean is not None:
        if abs(provided_mean - imt_mean) > 0.05:
            confidence_hints.append("LOW")
            warnings.append(
                f"Provided mean {provided_mean} differs from computed mean {imt_mean:.4f}"
            )

    # Physiological range check
    phys = guidelines.get("physiological_range", {})
    for field, value in [("right_imt", right_imt), ("left_imt", left_imt)]:
        if value is not None:
            if not (phys["min"] <= value <= phys["max"]):
                confidence_hints.append("LOW")
                warnings.append(f"{field}={value} outside physiological range [{phys['min']}, {phys['max']}]")

    # Risk category
    risk_category: str | None = None
    if imt_mean is not None:
        risk_category = _get_risk_category(imt_mean, guidelines)
    else:
        confidence_hints.append("LOW")
        warnings.append("No IMT values available")

    result: IMTResult = {
        "right_imt": right_imt,
        "left_imt": left_imt,
        "imt_mean": imt_mean,
        "risk_category": risk_category,
    }

    confidence = _resolve_confidence(confidence_hints)
    human_review_flag = confidence == "LOW"

    audit_entry: AuditEntry = {
        "node": "imt_agent",
        "action": "classify",
        "details": {
            "confidence": confidence,
            "risk_category": risk_category,
            "imt_mean": imt_mean,
            "warnings": warnings,
        },
    }

    return {
        "specialist_result": dict(result),
        "confidence": confidence,
        "human_review_flag": human_review_flag,
        "audit_log": [audit_entry],
    }
