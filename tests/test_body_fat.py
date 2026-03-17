import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agents.specialists.body_fat_agent import body_fat_agent_node
from state import WorkflowState


def _make_state(extracted_values: dict) -> WorkflowState:
    return {
        "input_type": "text",
        "exam_type": "BODY_FAT",
        "raw_input": extracted_values,
        "extracted_values": extracted_values,
        "specialist_result": {},
        "confidence": None,
        "human_review_flag": False,
        "reporting_style": "hospital",
        "audit_log": [],
        "validation_log": [],
        "draft_report": None,
    }


class TestBodyFatAgent:
    def test_obese_vat(self):
        state = _make_state({"vat_area": 120.0})
        result = body_fat_agent_node(state)
        assert result["confidence"] == "HIGH"
        assert result["specialist_result"]["obesity_flag"] is True

    def test_non_obese_vat(self):
        state = _make_state({"vat_area": 80.0})
        result = body_fat_agent_node(state)
        assert result["specialist_result"]["obesity_flag"] is False

    def test_missing_vat_triggers_low(self):
        state = _make_state({"sat_area": 200.0})
        result = body_fat_agent_node(state)
        assert result["confidence"] == "LOW"
        assert result["human_review_flag"]

    def test_hu_out_of_range_triggers_low(self):
        state = _make_state({"vat_area": 90.0, "hu_value": 50.0})  # 50 > -30
        result = body_fat_agent_node(state)
        assert result["confidence"] == "LOW"

    def test_valid_hu_range(self):
        state = _make_state({"vat_area": 90.0, "hu_value": -100.0})
        result = body_fat_agent_node(state)
        assert result["specialist_result"]["hu_range_ok"] is True
        assert result["confidence"] == "HIGH"

    def test_sat_optional_no_penalty(self):
        # sat_area missing — should not lower confidence
        state = _make_state({"vat_area": 90.0})
        result = body_fat_agent_node(state)
        assert result["confidence"] == "HIGH"

    def test_audit_log_populated(self):
        state = _make_state({"vat_area": 90.0})
        result = body_fat_agent_node(state)
        assert len(result["audit_log"]) == 1
        assert result["audit_log"][0]["node"] == "body_fat_agent"
