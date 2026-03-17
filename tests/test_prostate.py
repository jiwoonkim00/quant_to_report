import pytest
import math
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agents.specialists.prostate_agent import prostate_agent_node
from state import WorkflowState


def _make_state(extracted_values: dict) -> WorkflowState:
    return {
        "input_type": "text",
        "exam_type": "PROSTATE",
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


class TestProstateAgent:
    def test_volume_formula(self):
        """L=4.5, H=4.0, W=3.5 → ~32.99 mL"""
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5})
        result = prostate_agent_node(state)
        expected = math.pi / 6.0 * 4.5 * 4.0 * 3.5
        assert result["specialist_result"]["computed_volume"] == pytest.approx(expected, rel=1e-5)
        assert result["specialist_result"]["computed_volume"] == pytest.approx(32.987, abs=0.01)

    def test_insurance_threshold_above_30(self):
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5})
        result = prostate_agent_node(state)
        assert result["specialist_result"]["insurance_threshold_met"] is True

    def test_insurance_threshold_below_30(self):
        state = _make_state({"length": 3.0, "height": 3.0, "width": 3.0})
        result = prostate_agent_node(state)
        expected_vol = math.pi / 6.0 * 3.0 * 3.0 * 3.0
        assert result["specialist_result"]["insurance_threshold_met"] is (expected_vol > 30.0)

    def test_volume_mismatch_triggers_low(self):
        # computed ~32.99, provided 25.0 → >5% diff
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5, "prostate_volume": 25.0})
        result = prostate_agent_node(state)
        assert result["confidence"] == "LOW"
        assert result["human_review_flag"]

    def test_missing_dimension_triggers_medium(self):
        state = _make_state({"length": 4.5, "height": 4.0})  # missing width
        result = prostate_agent_node(state)
        assert result["confidence"] == "MEDIUM"

    def test_high_confidence_with_all_dims(self):
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5})
        result = prostate_agent_node(state)
        assert result["confidence"] == "HIGH"

    def test_psa_stored(self):
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5, "psa": 4.2})
        result = prostate_agent_node(state)
        assert result["specialist_result"]["psa"] == pytest.approx(4.2)

    def test_audit_log_populated(self):
        state = _make_state({"length": 4.5, "height": 4.0, "width": 3.5})
        result = prostate_agent_node(state)
        assert len(result["audit_log"]) == 1
        assert result["audit_log"][0]["node"] == "prostate_agent"
