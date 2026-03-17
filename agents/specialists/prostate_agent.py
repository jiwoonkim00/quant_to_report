from __future__ import annotations
import json
import math
import os
from typing import Any
from state import WorkflowState, AuditEntry, ProstateResult

_GUIDELINES_PATH = os.path.join(os.path.dirname(__file__), "../../guidelines/prostate_guidelines.json")


def _load_guidelines() -> dict:
    with open(_GUIDELINES_PATH) as f:
        return json.load(f)


def _resolve_confidence(hints: list[str]) -> str:
    if "LOW" in hints:
        return "LOW"
    if "MEDIUM" in hints:
        return "MEDIUM"
    return "HIGH"


def prostate_agent_node(state: WorkflowState) -> dict:
    """Compute prostate volume and check insurance threshold."""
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

    length = safe_float("length")
    height = safe_float("height")
    width = safe_float("width")
    provided_volume = safe_float("prostate_volume")
    psa = safe_float("psa")

    # Compute volume: pi/6 * L * H * W (ellipsoid formula)
    computed_volume: float | None = None
    if all(v is not None for v in [length, height, width]):
        computed_volume = math.pi / 6.0 * length * height * width
    else:
        missing_dims = [k for k, v in [("length", length), ("height", height), ("width", width)] if v is None]
        if missing_dims:
            confidence_hints.append("MEDIUM")
            warnings.append(f"Missing dimensions: {missing_dims}")

    # Use computed volume; fall back to provided
    volume_to_use = computed_volume if computed_volume is not None else provided_volume

    # Validate provided vs computed
    if computed_volume is not None and provided_volume is not None:
        tolerance_pct = guidelines.get("volume_tolerance_percent", 5.0)
        diff_pct = abs(computed_volume - provided_volume) / max(computed_volume, 0.001) * 100
        if diff_pct > tolerance_pct:
            confidence_hints.append("LOW")
            warnings.append(
                f"Volume mismatch: computed={computed_volume:.2f}, provided={provided_volume:.2f}, "
                f"diff={diff_pct:.1f}%"
            )

    # Physiological range check
    phys = guidelines.get("physiological_ranges", {})
    if volume_to_use is not None:
        vol_range = phys.get("volume", {})
        if vol_range and not (vol_range["min"] <= volume_to_use <= vol_range["max"]):
            confidence_hints.append("LOW")
            warnings.append(f"Volume {volume_to_use:.2f} mL outside physiological range")

    for dim, value in [("length", length), ("height", height), ("width", width)]:
        if value is not None:
            dim_range = phys.get(dim, {})
            if dim_range and not (dim_range["min"] <= value <= dim_range["max"]):
                confidence_hints.append("LOW")
                warnings.append(f"{dim}={value} cm outside physiological range")

    # Insurance threshold
    insurance_threshold = guidelines.get("insurance_threshold_ml", 30.0)
    insurance_threshold_met: bool | None = None
    if volume_to_use is not None:
        insurance_threshold_met = volume_to_use > insurance_threshold

    result: ProstateResult = {
        "length": length,
        "height": height,
        "width": width,
        "computed_volume": computed_volume,
        "provided_volume": provided_volume,
        "insurance_threshold_met": insurance_threshold_met,
        "psa": psa,
    }

    confidence = _resolve_confidence(confidence_hints)
    human_review_flag = confidence == "LOW"

    audit_entry: AuditEntry = {
        "node": "prostate_agent",
        "action": "classify",
        "details": {
            "confidence": confidence,
            "computed_volume": computed_volume,
            "insurance_threshold_met": insurance_threshold_met,
            "warnings": warnings,
        },
    }

    return {
        "specialist_result": dict(result),
        "confidence": confidence,
        "human_review_flag": human_review_flag,
        "audit_log": [audit_entry],
    }
