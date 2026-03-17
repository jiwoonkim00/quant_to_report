import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agents.specialists.imt_agent import imt_agent_node
from state import WorkflowState


def _make_state(extracted_values: dict) -> WorkflowState:
    return {
        "input_type": "text",
        "exam_type": "IMT",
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


class TestIMTAgent:
    def test_normal_bilateral(self):
        state = _make_state({"right_imt": 0.7, "left_imt": 0.8})
        result = imt_agent_node(state)
        assert result["confidence"] == "HIGH"
        assert result["specialist_result"]["risk_category"] == "Normal"
        assert result["specialist_result"]["imt_mean"] == pytest.approx(0.75)

    def test_borderline(self):
        state = _make_state({"right_imt": 1.0, "left_imt": 1.2})
        result = imt_agent_node(state)
        assert result["specialist_result"]["risk_category"] == "Borderline"

    def test_abnormal(self):
        state = _make_state({"right_imt": 1.6, "left_imt": 1.8})
        result = imt_agent_node(state)
        assert result["specialist_result"]["risk_category"] == "Abnormal"

    def test_unilateral_triggers_low(self):
        state = _make_state({"right_imt": 0.7})
        result = imt_agent_node(state)
        assert result["confidence"] == "LOW"
        assert result["human_review_flag"]

    def test_mean_inconsistency_triggers_low(self):
        state = _make_state({"right_imt": 0.7, "left_imt": 0.8, "imt_mean": 1.0})
        result = imt_agent_node(state)
        assert result["confidence"] == "LOW"

    def test_mean_computed_correctly(self):
        state = _make_state({"right_imt": 0.6, "left_imt": 0.9})
        result = imt_agent_node(state)
        assert result["specialist_result"]["imt_mean"] == pytest.approx(0.75)

    def test_audit_log_populated(self):
        state = _make_state({"right_imt": 0.7, "left_imt": 0.8})
        result = imt_agent_node(state)
        assert len(result["audit_log"]) == 1
        assert result["audit_log"][0]["node"] == "imt_agent"
