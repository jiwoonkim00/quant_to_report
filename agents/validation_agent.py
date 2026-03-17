from __future__ import annotations
from typing import Any
from state import WorkflowState, AuditEntry, ValidationEntry


SEVERITY_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def _min_severity(severities: list[str]) -> str:
    if not severities:
        return "HIGH"
    return min(severities, key=lambda s: SEVERITY_ORDER.get(s, 0))


def _run_cac_validations(specialist_result: dict) -> list[ValidationEntry]:
    entries: list[ValidationEntry] = []

    total = specialist_result.get("total_score")
    computed = specialist_result.get("computed_sum")

    entries.append({
        "rule": "cac_score_present",
        "passed": total is not None or computed is not None,
        "severity": "LOW" if (total is None and computed is None) else "HIGH",
        "message": "CAC score must be present" if total is None else "CAC score present",
    })

    if total is not None and computed is not None:
        diff = abs(total - computed)
        entries.append({
            "rule": "cac_sum_consistency",
            "passed": diff <= 1.0,
            "severity": "LOW" if diff > 1.0 else "HIGH",
            "message": f"Sum diff={diff:.2f}" + (" (>1.0 tolerance)" if diff > 1.0 else ""),
        })

    risk = specialist_result.get("risk_category")
    entries.append({
        "rule": "risk_category_assigned",
        "passed": risk is not None,
        "severity": "MEDIUM" if risk is None else "HIGH",
        "message": "Risk category assigned" if risk else "Risk category missing",
    })

    return entries


def _run_imt_validations(specialist_result: dict) -> list[ValidationEntry]:
    entries: list[ValidationEntry] = []

    right = specialist_result.get("right_imt")
    left = specialist_result.get("left_imt")
    mean = specialist_result.get("imt_mean")

    bilateral = right is not None and left is not None
    entries.append({
        "rule": "imt_bilateral",
        "passed": bilateral,
        "severity": "LOW" if not bilateral else "HIGH",
        "message": "Bilateral IMT measurement required" if not bilateral else "Bilateral IMT present",
    })

    if right is not None and left is not None and mean is not None:
        expected_mean = (right + left) / 2.0
        diff = abs(mean - expected_mean)
        entries.append({
            "rule": "imt_mean_consistency",
            "passed": diff <= 0.05,
            "severity": "LOW" if diff > 0.05 else "HIGH",
            "message": f"Mean diff={diff:.4f}" + (" (inconsistent)" if diff > 0.05 else ""),
        })

    return entries


def _run_prostate_validations(specialist_result: dict) -> list[ValidationEntry]:
    entries: list[ValidationEntry] = []

    computed = specialist_result.get("computed_volume")
    provided = specialist_result.get("provided_volume")

    volume_available = computed is not None or provided is not None
    entries.append({
        "rule": "prostate_volume_available",
        "passed": volume_available,
        "severity": "LOW" if not volume_available else "HIGH",
        "message": "Prostate volume available" if volume_available else "No volume data",
    })

    if computed is not None and provided is not None:
        diff_pct = abs(computed - provided) / max(computed, 0.001) * 100
        entries.append({
            "rule": "prostate_volume_consistency",
            "passed": diff_pct <= 5.0,
            "severity": "LOW" if diff_pct > 5.0 else "HIGH",
            "message": f"Volume diff={diff_pct:.1f}%" + (" (>5% tolerance)" if diff_pct > 5.0 else ""),
        })

    return entries


def _run_body_fat_validations(specialist_result: dict) -> list[ValidationEntry]:
    entries: list[ValidationEntry] = []

    vat = specialist_result.get("vat_area")
    entries.append({
        "rule": "vat_area_present",
        "passed": vat is not None,
        "severity": "LOW" if vat is None else "HIGH",
        "message": "VAT area required for obesity classification" if vat is None else "VAT area present",
    })

    hu = specialist_result.get("hu_value")
    hu_ok = specialist_result.get("hu_range_ok")
    if hu is not None:
        entries.append({
            "rule": "hu_range_valid",
            "passed": hu_ok is True,
            "severity": "LOW" if hu_ok is False else "HIGH",
            "message": f"HU={hu} {'in' if hu_ok else 'outside'} adipose range",
        })

    return entries


VALIDATION_RUNNERS = {
    "CAC": _run_cac_validations,
    "IMT": _run_imt_validations,
    "PROSTATE": _run_prostate_validations,
    "BODY_FAT": _run_body_fat_validations,
}


def validation_agent_node(state: WorkflowState) -> dict:
    """Re-run all validation rules and produce final confidence verdict."""
    exam_type = state.get("exam_type")
    specialist_result = state.get("specialist_result", {})

    try:
        runner = VALIDATION_RUNNERS.get(exam_type or "")
        if runner is None:
            raise ValueError(f"Unknown exam_type: {exam_type}")

        validation_entries = runner(specialist_result)

        # Compute final confidence from failures
        failure_severities = [
            e["severity"] for e in validation_entries if not e["passed"]
        ]
        final_confidence = _min_severity(failure_severities) if failure_severities else "HIGH"

        human_review_flag = final_confidence == "LOW"

    except Exception as exc:
        validation_entries = [{
            "rule": "validation_exception",
            "passed": False,
            "severity": "LOW",
            "message": f"Validation error: {exc}",
        }]
        final_confidence = "LOW"
        human_review_flag = True

    audit_entry: AuditEntry = {
        "node": "validation_agent",
        "action": "validate",
        "details": {
            "final_confidence": final_confidence,
            "human_review_flag": human_review_flag,
            "failure_count": sum(1 for e in validation_entries if not e["passed"]),
        },
    }

    return {
        "confidence": final_confidence,
        "human_review_flag": human_review_flag,
        "validation_log": validation_entries,
        "audit_log": [audit_entry],
    }
