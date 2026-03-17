from __future__ import annotations
import io
from typing import Any
from state import WorkflowState, AuditEntry

_ocr_reader = None


def _get_reader():
    """Lazy singleton for easyocr Reader (init takes 5-10s)."""
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        _ocr_reader = easyocr.Reader(['ko', 'en'], gpu=False)
    return _ocr_reader


def ocr_extractor_node(state: WorkflowState) -> dict:
    """Extract text from image using OCR, then pass to text_parser."""
    raw_input = state["raw_input"]
    warnings: list[str] = []

    try:
        reader = _get_reader()

        if isinstance(raw_input, bytes):
            image_data = raw_input
        else:
            # PIL Image or numpy array
            from PIL import Image
            import numpy as np
            if isinstance(raw_input, Image.Image):
                buf = io.BytesIO()
                raw_input.save(buf, format="PNG")
                image_data = buf.getvalue()
            elif isinstance(raw_input, np.ndarray):
                image_data = raw_input
            else:
                image_data = raw_input

        results = reader.readtext(image_data)

        # Sort by y-coordinate then x-coordinate
        results_sorted = sorted(results, key=lambda r: (r[0][0][1], r[0][0][0]))

        # Concatenate text with confidence > 0.5
        text_parts = [text for bbox, text, conf in results_sorted if conf > 0.5]
        concatenated_text = " ".join(text_parts)

    except Exception as exc:
        concatenated_text = ""
        warnings.append(f"OCR error: {exc}")

    # Pass to text_parser
    from agents.extraction.text_parser import parse_text
    exam_type = state.get("exam_type")
    extracted = parse_text(concatenated_text, exam_type) if exam_type else {}

    audit_entry: AuditEntry = {
        "node": "ocr_extractor",
        "action": "extract",
        "details": {
            "text_length": len(concatenated_text),
            "extracted_keys": list(extracted.keys()),
            "warnings": warnings,
        },
    }

    return {
        "extracted_values": extracted,
        "audit_log": [audit_entry],
    }
