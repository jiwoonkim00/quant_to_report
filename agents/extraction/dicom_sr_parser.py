from __future__ import annotations
import io
from typing import Any
from state import WorkflowState, AuditEntry

FIELD_MAP = {
    "Agatston Score": "total_score",
    "Calcium Score": "total_score",
    "LAD Score": "LAD",
    "LCX Score": "LCX",
    "RCA Score": "RCA",
    "Intima-Media Thickness Right": "right_imt",
    "Intima-Media Thickness Left": "left_imt",
    "IMT Right": "right_imt",
    "IMT Left": "left_imt",
    "Prostate Volume": "prostate_volume",
    "PSA": "psa",
    "Prostate Length": "length",
    "Prostate Height": "height",
    "Prostate Width": "width",
    "Visceral Adipose Tissue Area": "vat_area",
    "Subcutaneous Adipose Tissue Area": "sat_area",
    "VAT Area": "vat_area",
    "SAT Area": "sat_area",
}

SECONDARY_CAPTURE_SOP = "1.2.840.10008.5.1.4.1.1.7"


def dicom_sr_parser_node(state: WorkflowState) -> dict:
    """Parse DICOM SR bytes into extracted_values."""
    raw_input = state["raw_input"]
    extracted: dict[str, Any] = {}
    warnings: list[str] = []

    try:
        import pydicom

        if isinstance(raw_input, bytes):
            ds = pydicom.dcmread(io.BytesIO(raw_input))
        else:
            ds = pydicom.dcmread(raw_input)

        sop_class = getattr(ds, "SOPClassUID", None)
        if sop_class and str(sop_class) == SECONDARY_CAPTURE_SOP:
            warnings.append("Secondary Capture SOP — falling through to OCR")
            # Fall through to OCR by returning minimal extracted values
            return {
                "extracted_values": {},
                "input_type": "image",
                "audit_log": [{
                    "node": "dicom_sr_parser",
                    "action": "fallthrough_to_ocr",
                    "details": {"reason": "Secondary Capture SOP class"},
                }],
            }

        # Traverse ContentSequence for NUM value types
        content_seq = getattr(ds, "ContentSequence", [])
        _traverse_content_sequence(content_seq, extracted)

    except Exception as exc:
        warnings.append(f"DICOM parse error: {exc}")

    audit_entry: AuditEntry = {
        "node": "dicom_sr_parser",
        "action": "parse",
        "details": {"extracted_keys": list(extracted.keys()), "warnings": warnings},
    }

    return {
        "extracted_values": extracted,
        "audit_log": [audit_entry],
    }


def _traverse_content_sequence(seq, extracted: dict) -> None:
    """Recursively traverse DICOM ContentSequence for NUM items."""
    for item in seq:
        value_type = getattr(item, "ValueType", None)
        if value_type == "NUM":
            concept = getattr(item, "ConceptNameCodeSequence", [])
            if concept:
                meaning = getattr(concept[0], "CodeMeaning", "")
                canonical_key = FIELD_MAP.get(meaning)
                if canonical_key:
                    measured = getattr(item, "MeasuredValueSequence", [])
                    if measured:
                        numeric_val = getattr(measured[0], "NumericValue", None)
                        if numeric_val is not None:
                            extracted[canonical_key] = float(numeric_val)

        child_seq = getattr(item, "ContentSequence", [])
        if child_seq:
            _traverse_content_sequence(child_seq, extracted)
