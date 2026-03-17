from __future__ import annotations
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from langgraph.graph import StateGraph, END
from state import WorkflowState
from agents.router import (
    router_node,
    route_by_input_type,
    route_by_exam_type,
    route_by_confidence,
)
from agents.extraction.dicom_sr_parser import dicom_sr_parser_node
from agents.extraction.ocr_extractor import ocr_extractor_node
from agents.extraction.text_parser import text_parser_node
from agents.specialists.cac_agent import cac_agent_node
from agents.specialists.imt_agent import imt_agent_node
from agents.specialists.prostate_agent import prostate_agent_node
from agents.specialists.body_fat_agent import body_fat_agent_node
from agents.validation_agent import validation_agent_node
from agents.report_composer import report_composer_node, human_review_gate_node


def build_graph() -> StateGraph:
    builder = StateGraph(WorkflowState)

    # Add all nodes
    builder.add_node("router", router_node)
    builder.add_node("dicom_sr_parser", dicom_sr_parser_node)
    builder.add_node("ocr_extractor", ocr_extractor_node)
    builder.add_node("text_parser", text_parser_node)
    builder.add_node("route_by_exam_type_node", _route_by_exam_type_passthrough)
    builder.add_node("cac_agent", cac_agent_node)
    builder.add_node("imt_agent", imt_agent_node)
    builder.add_node("prostate_agent", prostate_agent_node)
    builder.add_node("body_fat_agent", body_fat_agent_node)
    builder.add_node("validation_agent", validation_agent_node)
    builder.add_node("report_composer", report_composer_node)
    builder.add_node("human_review_gate", human_review_gate_node)

    # Entry point
    builder.set_entry_point("router")

    # Router → extraction layer
    builder.add_conditional_edges(
        "router",
        route_by_input_type,
        {
            "dicom_sr": "dicom_sr_parser",
            "image": "ocr_extractor",
            "text": "text_parser",
        },
    )

    # Extraction layer → route by exam type
    for extractor in ["dicom_sr_parser", "ocr_extractor", "text_parser"]:
        builder.add_conditional_edges(
            extractor,
            route_by_exam_type,
            {
                "cac_agent": "cac_agent",
                "imt_agent": "imt_agent",
                "prostate_agent": "prostate_agent",
                "body_fat_agent": "body_fat_agent",
            },
        )

    # Specialist agents → validation
    for agent in ["cac_agent", "imt_agent", "prostate_agent", "body_fat_agent"]:
        builder.add_edge(agent, "validation_agent")

    # Validation → confidence routing
    builder.add_conditional_edges(
        "validation_agent",
        route_by_confidence,
        {
            "HIGH_MEDIUM": "report_composer",
            "LOW": "human_review_gate",
        },
    )

    # Terminal nodes
    builder.add_edge("report_composer", END)
    builder.add_edge("human_review_gate", END)

    return builder.compile()


def _route_by_exam_type_passthrough(state: WorkflowState) -> dict:
    """No-op passthrough node (unused, routing done via conditional edges)."""
    return {}


# Compiled graph singleton
_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph
