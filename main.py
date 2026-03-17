from __future__ import annotations
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import json
import argparse
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator

from state import WorkflowState
from graph import get_graph

app = FastAPI(
    title="Quant-to-Report AI Agent",
    description="Medical imaging quantitative analysis to Korean radiology report generation",
    version="1.0.0",
)


class WorkflowRequest(BaseModel):
    input_type: Literal["dicom_sr", "image", "text"] | None = None
    exam_type: Literal["CAC", "IMT", "PROSTATE", "BODY_FAT"] | None = None
    raw_input: Any
    reporting_style: Literal["hospital", "screening_center"] = "hospital"


class WorkflowResponse(BaseModel):
    draft_report: str | None
    confidence: str | None
    human_review_flag: bool
    specialist_result: dict[str, Any]
    validation_log: list[dict[str, Any]]
    audit_log: list[dict[str, Any]]


@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok", "model": "claude-sonnet-4-6"}


@app.post("/api/v1/workflow/run", response_model=WorkflowResponse)
async def run_workflow(request: WorkflowRequest):
    initial_state: WorkflowState = {
        "input_type": request.input_type,
        "exam_type": request.exam_type,
        "raw_input": request.raw_input,
        "extracted_values": {},
        "specialist_result": {},
        "confidence": None,
        "human_review_flag": False,
        "reporting_style": request.reporting_style,
        "audit_log": [],
        "validation_log": [],
        "draft_report": None,
    }

    try:
        graph = get_graph()
        final_state = graph.invoke(initial_state)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Workflow error: {exc}")

    return WorkflowResponse(
        draft_report=final_state.get("draft_report"),
        confidence=final_state.get("confidence"),
        human_review_flag=final_state.get("human_review_flag", False),
        specialist_result=final_state.get("specialist_result", {}),
        validation_log=final_state.get("validation_log", []),
        audit_log=final_state.get("audit_log", []),
    )


def cli_main():
    parser = argparse.ArgumentParser(description="Quant-to-Report CLI")
    parser.add_argument("--input-type", choices=["dicom_sr", "image", "text"], default="text")
    parser.add_argument("--exam-type", choices=["CAC", "IMT", "PROSTATE", "BODY_FAT"])
    parser.add_argument("--raw-input", type=str, help="JSON string of input data")
    parser.add_argument("--style", choices=["hospital", "screening_center"], default="hospital")
    args = parser.parse_args()

    raw_input = args.raw_input
    if raw_input:
        try:
            raw_input = json.loads(raw_input)
        except json.JSONDecodeError:
            pass

    initial_state: WorkflowState = {
        "input_type": args.input_type,
        "exam_type": args.exam_type,
        "raw_input": raw_input,
        "extracted_values": {},
        "specialist_result": {},
        "confidence": None,
        "human_review_flag": False,
        "reporting_style": args.style,
        "audit_log": [],
        "validation_log": [],
        "draft_report": None,
    }

    graph = get_graph()
    final_state = graph.invoke(initial_state)

    print("\n=== Workflow Result ===")
    print(f"Confidence: {final_state.get('confidence')}")
    print(f"Human Review Flag: {final_state.get('human_review_flag')}")
    print(f"\nDraft Report:\n{final_state.get('draft_report')}")
    print(f"\nAudit Log Entries: {len(final_state.get('audit_log', []))}")


if __name__ == "__main__":
    cli_main()
