from __future__ import annotations
import json
import os
from typing import Any
from state import WorkflowState, AuditEntry, BodyFatResult

_GUIDELINES_PATH = os.path.join(os.path.dirname(__file__), "../../guidelines/body_fat_guidelines.json")


def _load_guidelines() -> dict:
    with open(_GUIDELINES_PATH) as f:
        return json.load(f)


def _resolve_confidence(hints: list[str]) -> str:
    if "LOW" in hints:
        return "LOW"
    if "MEDIUM" in hints:
        return "MEDIUM"
    return "HIGH"


def body_fat_agent_node(state: WorkflowState) -> dict:
    """Classify body fat risk based on VAT area and HU values."""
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

    vat_area = safe_float("vat_area")
    sat_area = safe_float("sat_area")
    hu_value = safe_float("hu_value")

    # Missing VAT → LOW + flag
    obesity_flag: bool | None = None
    if vat_area is None:
        confidence_hints.append("LOW")
        warnings.append("Missing vat_area — required for obesity classification")
    else:
        vat_threshold = guidelines.get("vat_obesity_threshold_cm2", 100.0)
        obesity_flag = vat_area > vat_threshold

        # Physiological range check for VAT
        phys = guidelines.get("physiological_ranges", {})
        vat_range = phys.get("vat_area", {})
        if vat_range and not (vat_range["min"] <= vat_area <= vat_range["max"]):
            confidence_hints.append("LOW")
            warnings.append(f"vat_area={vat_area} outside physiological range")

    # HU range check
    hu_range_ok: bool | None = None
    if hu_value is not None:
        hu_range = guidelines.get("hu_adipose_range", {})
        hu_range_ok = hu_range["min"] <= hu_value <= hu_range["max"]
        if not hu_range_ok:
            confidence_hints.append("LOW")
            warnings.append(
                f"HU value {hu_value} outside adipose range [{hu_range['min']}, {hu_range['max']}]"
            )

    # sat_area is optional — no confidence penalty

    result: BodyFatResult = {
        "vat_area": vat_area,
        "sat_area": sat_area,
        "obesity_flag": obesity_flag,
        "hu_range_ok": hu_range_ok,
        "hu_value": hu_value,
    }

    confidence = _resolve_confidence(confidence_hints)
    human_review_flag = confidence == "LOW"

    audit_entry: AuditEntry = {
        "node": "body_fat_agent",
        "action": "classify",
        "details": {
            "confidence": confidence,
            "obesity_flag": obesity_flag,
            "warnings": warnings,
        },
    }

    return {
        "specialist_result": dict(result),
        "confidence": confidence,
        "human_review_flag": human_review_flag,
        "audit_log": [audit_entry],
    }
