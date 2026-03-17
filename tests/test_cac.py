import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agents.specialists.cac_agent import cac_agent_node
from state import WorkflowState


def _make_state(extracted_values: dict) -> WorkflowState:
    return {
        "input_type": "text",
        "exam_type": "CAC",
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


class TestCACAgent:
    def test_high_confidence_complete_data(self):
        state = _make_state({"total_score": 300, "LAD": 150, "LCX": 100, "RCA": 50})
        result = cac_agent_node(state)
        assert result["confidence"] == "HIGH"
        assert result["specialist_result"]["risk_category"] == "Moderate"
        assert result["specialist_result"]["computed_sum"] == 300.0
        assert not result["human_review_flag"]

    def test_none_category(self):
        state = _make_state({"total_score": 0, "LAD": 0, "LCX": 0, "RCA": 0})
        result = cac_agent_node(state)
        assert result["specialist_result"]["risk_category"] == "None"

    def test_minimal_category(self):
        state = _make_state({"total_score": 50, "LAD": 30, "LCX": 10, "RCA": 10})
        result = cac_agent_node(state)
        assert result["specialist_result"]["risk_category"] == "Minimal"

    def test_extensive_category(self):
        state = _make_state({"total_score": 450, "LAD": 200, "LCX": 150, "RCA": 100})
        result = cac_agent_node(state)
        assert result["specialist_result"]["risk_category"] == "Extensive"

    def test_sum_mismatch_triggers_low(self):
        # Total says 300 but sum is 250 → LOW
        state = _make_state({"total_score": 300, "LAD": 100, "LCX": 100, "RCA": 50})
        result = cac_agent_node(state)
        assert result["confidence"] == "LOW"
        assert result["human_review_flag"]

    def test_missing_vessels_triggers_medium(self):
        state = _make_state({"total_score": 150})
        result = cac_agent_node(state)
        assert result["confidence"] == "MEDIUM"

    def test_no_score_triggers_low(self):
        state = _make_state({})
        result = cac_agent_node(state)
        assert result["confidence"] == "LOW"

    def test_audit_log_populated(self):
        state = _make_state({"total_score": 100, "LAD": 50, "LCX": 30, "RCA": 20})
        result = cac_agent_node(state)
        assert len(result["audit_log"]) == 1
        assert result["audit_log"][0]["node"] == "cac_agent"
