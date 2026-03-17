# Quant-to-Report AI Agent System

## Overview
Medical imaging AI agent that takes quantitative values from diagnostic imaging equipment and generates standardized Korean radiology report drafts.

## Architecture
- **Workflow A**: Fully automated draft pipeline with confidence-based human review gates
- **LangGraph StateGraph**: Manages node routing and state persistence
- **Claude API**: Used ONLY in `report_composer.py` for language generation
- **Deterministic Python**: ALL numeric calculations are pure Python — no LLM involvement

## Key Rules
1. Never use LLM for numeric calculations
2. All medical thresholds come from `guidelines/*.json`
3. `audit_log` and `validation_log` are append-only (operator.add reducer)
4. LOW confidence → human_review_gate, never reaches report_composer

## Environment
- `ANTHROPIC_API_KEY`: Required for report_composer node

## Running
```bash
pip install -r requirements.txt
pytest tests/ -v
uvicorn main:app --reload
```
