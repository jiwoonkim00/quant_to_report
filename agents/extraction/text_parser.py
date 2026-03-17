from __future__ import annotations
import re
from typing import Any
from state import WorkflowState, AuditEntry

PATTERN_MAP: dict[str, dict[str, str]] = {
    "CAC": {
        "total_score": r"(?:total|agatston|calcium)[\s_]*score[:\s]+(?P<total_score>[\d.]+)",
        "LAD": r"LAD[:\s]+(?P<LAD>[\d.]+)",
        "LCX": r"LCX[:\s]+(?P<LCX>[\d.]+)",
        "RCA": r"RCA[:\s]+(?P<RCA>[\d.]+)",
    },
    "IMT": {
        "right_imt": r"(?:right|우측)[:\s]*(?:imt|IMT|intima)[:\s]+(?P<right_imt>[\d.]+)",
        "left_imt": r"(?:left|좌측)[:\s]*(?:imt|IMT|intima)[:\s]+(?P<left_imt>[\d.]+)",
        "imt_mean": r"(?:mean|평균)[:\s]*(?:imt|IMT)[:\s]+(?P<imt_mean>[\d.]+)",
    },
    "PROSTATE": {
        "length": r"(?:length|길이|종경)[:\s]+(?P<length>[\d.]+)",
        "height": r"(?:height|높이|전후경)[:\s]+(?P<height>[\d.]+)",
        "width": r"(?:width|너비|횡경)[:\s]+(?P<width>[\d.]+)",
        "prostate_volume": r"(?:volume|용적)[:\s]+(?P<prostate_volume>[\d.]+)",
        "psa": r"PSA[:\s]+(?P<psa>[\d.]+)",
    },
    "BODY_FAT": {
        "vat_area": r"(?:VAT|vat|visceral)[:\s_]*(?:area)?[:\s]+(?P<vat_area>[\d.]+)",
        "sat_area": r"(?:SAT|sat|subcutaneous)[:\s_]*(?:area)?[:\s]+(?P<sat_area>[\d.]+)",
        "hu_value": r"(?:HU|hu|hounsfield)[:\s]+(?P<hu_value>[-\d.]+)",
    },
}


def parse_text(text: str, exam_type: str | None) -> dict[str, Any]:
    """Parse text input using regex patterns for the given exam_type."""
    extracted: dict[str, Any] = {}

    if exam_type not in PATTERN_MAP:
        return extracted

    patterns = PATTERN_MAP[exam_type]
    for field, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                value = float(match.group(field))
                # Unit normalization: IMT values > 3.0 assumed mm×10 → divide by 1000
                if exam_type == "IMT" and field in ("right_imt", "left_imt", "imt_mean"):
                    if value > 3.0:
                        value = value / 1000.0
                extracted[field] = value
            except (ValueError, IndexError):
                pass

    return extracted


def text_parser_node(state: WorkflowState) -> dict:
    """Parse text/dict input into extracted_values."""
    raw_input = state["raw_input"]
    warnings: list[str] = []
    extracted: dict[str, Any] = {}

    if isinstance(raw_input, dict):
        # Direct dict input — use as-is after type coercion
        for k, v in raw_input.items():
            try:
                extracted[k] = float(v) if v is not None else None
            except (ValueError, TypeError):
                extracted[k] = v
    elif isinstance(raw_input, str):
        exam_type = state.get("exam_type")
        extracted = parse_text(raw_input, exam_type)

        # Check for IMT unit normalization
        for field in ("right_imt", "left_imt", "imt_mean"):
            if field in extracted and extracted[field] is not None and extracted[field] > 3.0:
                original = extracted[field]
                extracted[field] = original / 1000.0
                warnings.append(f"{field} value {original} > 3.0, assumed mm×10, divided by 1000")
    else:
        warnings.append(f"Unexpected raw_input type: {type(raw_input)}")

    audit_entry: AuditEntry = {
        "node": "text_parser",
        "action": "parse",
        "details": {
            "extracted_keys": list(extracted.keys()),
            "warnings": warnings,
        },
    }

    return {
        "extracted_values": extracted,
        "audit_log": [audit_entry],
    }
