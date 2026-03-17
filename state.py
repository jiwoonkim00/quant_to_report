import operator
from typing import Any, Literal, Annotated, TypedDict


class AuditEntry(TypedDict):
    node: str
    action: str
    details: dict[str, Any]


class ValidationEntry(TypedDict):
    rule: str
    passed: bool
    severity: str
    message: str


class CACResult(TypedDict):
    total_score: float | None
    LAD: float | None
    LCX: float | None
    RCA: float | None
    computed_sum: float | None
    risk_category: str | None
    risk_level: int | None


class IMTResult(TypedDict):
    right_imt: float | None
    left_imt: float | None
    imt_mean: float | None
    risk_category: str | None


class ProstateResult(TypedDict):
    length: float | None
    height: float | None
    width: float | None
    computed_volume: float | None
    provided_volume: float | None
    insurance_threshold_met: bool | None
    psa: float | None


class BodyFatResult(TypedDict):
    vat_area: float | None
    sat_area: float | None
    obesity_flag: bool | None
    hu_range_ok: bool | None
    hu_value: float | None


class WorkflowState(TypedDict):
    input_type: Literal["dicom_sr", "image", "text"] | None
    exam_type: Literal["CAC", "IMT", "PROSTATE", "BODY_FAT"] | None
    raw_input: Any
    extracted_values: dict[str, Any]
    specialist_result: dict[str, Any]
    confidence: Literal["HIGH", "MEDIUM", "LOW"] | None
    human_review_flag: bool
    reporting_style: Literal["hospital", "screening_center"]
    audit_log: Annotated[list[AuditEntry], operator.add]
    validation_log: Annotated[list[ValidationEntry], operator.add]
    draft_report: str | None
