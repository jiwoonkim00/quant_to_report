from __future__ import annotations
import json
import os
from typing import Any
from state import WorkflowState, AuditEntry, CACResult

_GUIDELINES_PATH = os.path.join(os.path.dirname(__file__), "../../guidelines/cac_guidelines.json")


def _load_guidelines() -> dict:
    with open(_GUIDELINES_PATH) as f:
        return json.load(f)


def _resolve_confidence(hints: list[str]) -> str:
    if "LOW" in hints:
        return "LOW"
    if "MEDIUM" in hints:
        return "MEDIUM"
    return "HIGH"


def _get_risk_category(score: float, guidelines: dict) -> tuple[str, int]:
    for cat in guidelines["risk_categories"]:
        if cat["min"] <= score <= cat["max"]:
            return cat["category"], cat["level"]
    return "Unknown", -1


def cac_agent_node(state: WorkflowState) -> dict:
    """Classify CAC score risk and compute vessel sum."""
    extracted = state.get("extracted_values", {})
    guidelines = _load_guidelines()
    confidence_hints: list[str] = []
    warnings: list[str] = []

    # Cast values to float or None
    def safe_float(key: str) -> float | None:
        val = extracted.get(key)
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    total_score = safe_float("total_score")
    lad = safe_float("LAD")
    lcx = safe_float("LCX")
    rca = safe_float("RCA")

    # Compute vessel sum
    vessel_values = [v for v in [lad, lcx, rca] if v is not None]
    computed_sum = sum(vessel_values) if vessel_values else None

    # Validate sum consistency
    if total_score is not None and computed_sum is not None:
        tolerance = guidelines.get("sum_tolerance", 1.0)
        if abs(total_score - computed_sum) > tolerance:
            confidence_hints.append("LOW")
            warnings.append(
                f"Sum mismatch: total={total_score}, computed_sum={computed_sum}, "
                f"diff={abs(total_score - computed_sum):.2f}"
            )

    # Check for missing vessels
    missing = [v for v in ["LAD", "LCX", "RCA"] if extracted.get(v) is None]
    if missing:
        confidence_hints.append("MEDIUM")
        warnings.append(f"Missing vessel scores: {missing}")

    # Physiological range check
    phys = guidelines.get("physiological_ranges", {})
    for field, value in [("total_score", total_score), ("LAD", lad), ("LCX", lcx), ("RCA", rca)]:
        if value is not None and field in phys:
            r = phys[field]
            if not (r["min"] <= value <= r["max"]):
                confidence_hints.append("LOW")
                warnings.append(f"{field}={value} outside physiological range [{r['min']}, {r['max']}]")

    # Determine risk category
    score_for_risk = total_score if total_score is not None else computed_sum
    risk_category = None
    risk_level = None
    if score_for_risk is not None:
        risk_category, risk_level = _get_risk_category(score_for_risk, guidelines)
    else:
        confidence_hints.append("LOW")
        warnings.append("No CAC score available for risk classification")

    result: CACResult = {
        "total_score": total_score,
        "LAD": lad,
        "LCX": lcx,
        "RCA": rca,
        "computed_sum": computed_sum,
        "risk_category": risk_category,
        "risk_level": risk_level,
    }

    confidence = _resolve_confidence(confidence_hints)
    human_review_flag = confidence == "LOW"

    audit_entry: AuditEntry = {
        "node": "cac_agent",
        "action": "classify",
        "details": {
            "confidence": confidence,
            "risk_category": risk_category,
            "warnings": warnings,
        },
    }

    return {
        "specialist_result": dict(result),
        "confidence": confidence,
        "human_review_flag": human_review_flag,
        "audit_log": [audit_entry],
    }
