from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

PageType = Literal["bill", "discharge", "prescription", "lab", "id", "other"]
DecisionType = Literal["approve", "partial", "reject", "query"]
ClaimStatus = Literal["queued", "processing", "ready", "failed"]


class LineItem(BaseModel):
    description: str
    amount: float
    category: str = "other"
    page_index: int = 0
    file_name: str = ""


class LineAdjudication(BaseModel):
    description: str
    category: str
    billed_amount: float
    deducted_amount: float
    payable_amount: float
    reason: str
    clause: Optional[str] = None
    file_name: str = ""
    page_index: int = 0


class ExtractedPage(BaseModel):
    file_name: str
    page_index: int = 0
    page_type: PageType = "other"
    confidence: float = 0.0
    sha256: str = ""
    dhash: str = ""
    patient_name: Optional[str] = None
    age: Optional[int] = None
    dob: Optional[str] = None
    sex: Optional[str] = None
    policy_number: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    bill_date: Optional[str] = None
    bill_number: Optional[str] = None
    hospital_name: Optional[str] = None
    diagnosis: Optional[str] = None
    procedure: Optional[str] = None
    is_accident: bool = False
    is_icu: bool = False
    room_type: Optional[str] = None
    room_rate_per_day: Optional[float] = None
    room_days: Optional[int] = None
    declared_total: Optional[float] = None
    line_items: list[LineItem] = Field(default_factory=list)
    raw_text: str = ""
    language: str = "en"
    is_handwritten: bool = False
    tokens_in: int = 0
    tokens_out: int = 0


class PolicyInfo(BaseModel):
    policy_number: str
    plan: str
    member_name: str
    age: int
    gender: str = ""
    date_of_birth: str = ""
    sum_insured: float
    first_policy_start_date: str


class ClaimFields(BaseModel):
    patient_name: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    diagnosis: Optional[str] = None
    total_billed: float = 0.0
    policy_number: Optional[str] = None
    hospital_name: Optional[str] = None
    age: Optional[int] = None
    room_rate_per_day: Optional[float] = None
    room_days: Optional[int] = None
    is_icu: bool = False
    is_accident: bool = False


class FraudDetail(BaseModel):
    flag: str
    severity: Literal["high", "medium", "low"] = "high"
    clause: str = "7.4"
    message: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class AdjudicationResult(BaseModel):
    decision: DecisionType
    payable_amount: int
    total_billed: float
    non_payable_deduction: float = 0.0
    proportionate_deduction: float = 0.0
    room_rent_limit_per_day: Optional[float] = None
    room_rent_ratio: float = 1.0
    sub_limit_deduction: float = 0.0
    copay_deduction: float = 0.0
    copay_percent: float = 0.0
    waiting_period_violation: bool = False
    sum_insured_cap_deduction: float = 0.0
    reason: str
    policy_clauses: list[str] = Field(default_factory=list)
    line_items: list[LineAdjudication] = Field(default_factory=list)
    clause_reasoning: str = ""
    fraud_flags: list[str] = Field(default_factory=list)
    fraud_details: list[FraudDetail] = Field(default_factory=list)
    fields: ClaimFields
    field_sources: dict[str, dict[str, Any]] = Field(default_factory=dict)
    cost_inr_estimate: float = 0.0
    latency_ms: dict[str, int] = Field(default_factory=dict)


class EvalClaimRequest(BaseModel):
    claim_id: str
    policy_number: str
    files: list[str]
    network: bool = True


class OverrideRequest(BaseModel):
    decision: DecisionType
    payable_amount: float
    reason: str
    officer_name: str = "Priya Nair"


class ChatRequest(BaseModel):
    question: str
