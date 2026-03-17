import pytest
import sys
import os
from unittest.mock import patch, MagicMock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agents.validation_agent import validation_agent_node
from state import WorkflowState


def _make_state(exam_type: str, specialist_result: dict) -> WorkflowState:
    return {
        "input_type": "text",
        "exam_type": exam_type,
        "raw_input": {},
        "extracted_values": {},
        "specialist_result": specialist_result,
        "confidence": "HIGH",
        "human_review_flag": False,
        "reporting_style": "hospital",
        "audit_log": [],
        "validation_log": [],
        "draft_report": None,
    }


class TestValidationAgent:
    def test_cac_valid_passes(self):
        state = _make_state("CAC", {
            "total_score": 300.0,
            "computed_sum": 300.0,
            "risk_category": "Moderate",
        })
        result = validation_agent_node(state)
        assert result["confidence"] == "HIGH"
        assert not result["human_review_flag"]

    def test_cac_sum_mismatch_fails(self):
        state = _make_state("CAC", {
            "total_score": 300.0,
            "computed_sum": 250.0,
            "risk_category": "Moderate",
        })
        result = validation_agent_node(state)
        assert result["confidence"] == "LOW"

    def test_imt_unilateral_fails(self):
        state = _make_state("IMT", {
            "right_imt": 0.7,
            "left_imt": None,
            "imt_mean": 0.7,
            "risk_category": "Normal",
        })
        result = validation_agent_node(state)
        assert result["confidence"] == "LOW"

    def test_prostate_valid_passes(self):
        import math
        vol = math.pi / 6.0 * 4.5 * 4.0 * 3.5
        state = _make_state("PROSTATE", {
            "computed_volume": vol,
            "provided_volume": None,
            "insurance_threshold_met": True,
        })
        result = validation_agent_node(state)
        assert result["confidence"] == "HIGH"

    def test_body_fat_valid_passes(self):
        state = _make_state("BODY_FAT", {
            "vat_area": 120.0,
            "obesity_flag": True,
            "hu_range_ok": None,
            "hu_value": None,
        })
        result = validation_agent_node(state)
        assert result["confidence"] == "HIGH"

    def test_validation_log_entries_added(self):
        state = _make_state("CAC", {
            "total_score": 300.0,
            "computed_sum": 300.0,
            "risk_category": "Moderate",
        })
        result = validation_agent_node(state)
        assert len(result["validation_log"]) > 0

    def test_audit_log_entry_added(self):
        state = _make_state("CAC", {
            "total_score": 100.0,
            "computed_sum": 100.0,
            "risk_category": "Minimal",
        })
        result = validation_agent_node(state)
        assert len(result["audit_log"]) == 1
        assert result["audit_log"][0]["node"] == "validation_agent"


# Integration tests using full compiled graph
class TestIntegration:
    def _run_workflow(self, exam_type: str, raw_input: dict, mock_report: str = "테스트 보고서"):
        from graph import build_graph

        graph = build_graph()

        initial_state: WorkflowState = {
            "input_type": "text",
            "exam_type": exam_type,
            "raw_input": raw_input,
            "extracted_values": {},
            "specialist_result": {},
            "confidence": None,
            "human_review_flag": False,
            "reporting_style": "hospital",
            "audit_log": [],
            "validation_log": [],
            "draft_report": None,
        }

        mock_message = MagicMock()
        mock_message.content = [MagicMock(text=mock_report)]

        with patch("anthropic.Anthropic") as MockClient:
            mock_client_instance = MagicMock()
            MockClient.return_value = mock_client_instance
            mock_client_instance.messages.create.return_value = mock_message
            final_state = graph.invoke(initial_state)

        return final_state

    def test_integration_cac(self):
        final_state = self._run_workflow(
            "CAC",
            {"total_score": 300, "LAD": 150, "LCX": 100, "RCA": 50},
        )
        assert final_state["draft_report"] is not None
        assert final_state["confidence"] == "HIGH"
        assert not final_state["human_review_flag"]
        assert final_state["specialist_result"]["risk_category"] == "Moderate"
        assert len(final_state["audit_log"]) >= 3

    def test_integration_imt(self):
        final_state = self._run_workflow(
            "IMT",
            {"right_imt": 0.7, "left_imt": 0.8},
        )
        assert final_state["draft_report"] is not None
        assert final_state["confidence"] == "HIGH"
        assert final_state["specialist_result"]["risk_category"] == "Normal"

    def test_integration_prostate(self):
        import math
        final_state = self._run_workflow(
            "PROSTATE",
            {"length": 4.5, "height": 4.0, "width": 3.5},
        )
        assert final_state["draft_report"] is not None
        assert final_state["confidence"] == "HIGH"
        expected_vol = math.pi / 6.0 * 4.5 * 4.0 * 3.5
        assert final_state["specialist_result"]["computed_volume"] == pytest.approx(expected_vol, rel=1e-5)
        assert final_state["specialist_result"]["insurance_threshold_met"] is True

    def test_integration_body_fat(self):
        final_state = self._run_workflow(
            "BODY_FAT",
            {"vat_area": 120.0, "sat_area": 250.0},
        )
        assert final_state["draft_report"] is not None
        assert final_state["confidence"] == "HIGH"
        assert final_state["specialist_result"]["obesity_flag"] is True
