from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.fraud import detect_fraud_and_quality
from app.models import ClaimFields, ExtractedPage, FraudDetail, LineItem, PolicyInfo
from app.rules_engine import adjudicate_claim


def test_clm001_non_payables_approve():
    # Geeta Menon: Smart Health SI 500,000 -> limit 5,000/day. Room 5,000/day x 6 = 30,000 (no proportionate deduction).
    # Non-payables: Diet 400 + Gloves 250 = 650. Payable: 51,950 - 650 = 51,300 -> approve
    policy = PolicyInfo(
        policy_number="STH2400074",
        plan="Starr Smart Health",
        member_name="Geeta Menon",
        age=52,
        sum_insured=500000,
        first_policy_start_date="2023-01-01",
    )
    items = [
        LineItem(description="Room rent", amount=30000, category="room_rent"),
        LineItem(description="Nursing charges", amount=4800, category="nursing"),
        LineItem(description="Doctor visit charges", amount=7200, category="doctor"),
        LineItem(description="Pharmacy", amount=5300, category="pharmacy"),
        LineItem(description="Diagnostics", amount=2800, category="diagnostics"),
        LineItem(description="Consumables", amount=1200, category="consumables"),
        LineItem(description="Diet charges for attendant", amount=400, category="non_payable"),
        LineItem(description="Gloves", amount=250, category="non_payable"),
    ]
    fields = ClaimFields(
        patient_name="Geeta Menon",
        admission_date="2026-11-21",
        discharge_date="2026-11-27",
        diagnosis="Dengue fever",
        total_billed=51950,
        room_rate_per_day=5000,
        room_days=6,
    )
    res = adjudicate_claim(fields, items, policy)
    assert res.payable_amount == 51300
    assert res.decision == "approve"
    assert res.non_payable_deduction == 650
    assert res.proportionate_deduction == 0
    assert "5.1" in res.policy_clauses


def test_proportionate_deduction():
    # Smart Health SI 500,000 -> limit 5,000/day. Actual room 10,000/day -> ratio 0.5
    policy = PolicyInfo(
        policy_number="STH2402405",
        plan="Starr Smart Health",
        member_name="Test Patient",
        age=45,
        sum_insured=500000,
        first_policy_start_date="2023-01-01",
    )
    items = [
        LineItem(description="Room rent", amount=20000, category="room_rent"),
        LineItem(description="Nursing charges", amount=4000, category="nursing"),
        LineItem(description="Pharmacy", amount=5000, category="pharmacy"),  # NOT reduced
    ]
    fields = ClaimFields(
        patient_name="Test Patient",
        admission_date="2026-11-01",
        discharge_date="2026-11-03",
        diagnosis="Pneumonia",
        total_billed=29000,
        room_rate_per_day=10000,
        room_days=2,
    )
    res = adjudicate_claim(fields, items, policy)
    # room 10k + nursing 2k + pharmacy 5k = 17k
    assert res.payable_amount == 17000
    assert res.decision == "partial"
    assert "4.1" in res.policy_clauses
    assert "4.2" in res.policy_clauses


def test_cataract_sublimit_then_senior_copay():
    # Senior Care: cataract sub-limit 30,000, then 20% co-pay -> 24,000 (matches CLM013 & CLM018!)
    policy = PolicyInfo(
        policy_number="STH2400999",
        plan="Starr Senior Care",
        member_name="Naveen Joshi",
        age=68,
        sum_insured=500000,
        first_policy_start_date="2022-01-01",
    )
    items = [LineItem(description="Cataract surgery package", amount=84500, category="surgeon")]
    fields = ClaimFields(
        patient_name="Naveen Joshi",
        admission_date="2026-11-15",
        discharge_date="2026-11-16",
        diagnosis="Cataract",
        total_billed=84500,
    )
    res = adjudicate_claim(fields, items, policy)
    assert res.payable_amount == 24000
    assert res.decision == "partial"
    assert "4.3" in res.policy_clauses
    assert "6.1" in res.policy_clauses


def test_waiting_period_reject():
    policy = PolicyInfo(
        policy_number="STHNEW001",
        plan="Starr Family Floater",
        member_name="Ravi Kumar",
        age=40,
        sum_insured=500000,
        first_policy_start_date="2026-10-01",
    )
    items = [LineItem(description="Cataract surgery", amount=40000, category="surgeon")]
    fields = ClaimFields(
        patient_name="Ravi Kumar",
        admission_date="2026-11-15",
        discharge_date="2026-11-16",
        diagnosis="Cataract",
        total_billed=40000,
    )
    res = adjudicate_claim(fields, items, policy)
    assert res.payable_amount == 0
    assert res.decision == "reject"
    assert res.waiting_period_violation is True
    assert "3.2" in res.policy_clauses


def test_fraud_forces_query():
    from app.db import init_db
    init_db()
    policy = PolicyInfo(
        policy_number="STH2400074",
        plan="Starr Smart Health",
        member_name="Arvind Rao",
        age=44,
        sum_insured=500000,
        first_policy_start_date="2023-01-01",
    )
    items = [
        LineItem(description="Room rent", amount=10000, category="room_rent"),
        LineItem(description="Pharmacy", amount=5000, category="pharmacy"),
    ]
    fields = ClaimFields(
        patient_name="Arvind Rao",
        admission_date="2026-11-22",
        discharge_date="2026-11-17",  # impossible date
        diagnosis="Dengue fever",
        total_billed=20000,  # mismatch vs 15000
    )
    pages = [
        ExtractedPage(
            file_name="scan_01.pdf",
            page_type="bill",
            patient_name="Arvind Rao",
            admission_date="2026-11-22",
            discharge_date="2026-11-17",
            declared_total=20000,
            line_items=items,
        )
    ]
    findings = detect_fraud_and_quality("CLM_TEST", pages, fields, policy)
    flags = {f.flag for f in findings}
    assert "impossible_dates" in flags
    assert "total_mismatch" in flags
    res = adjudicate_claim(fields, items, policy, fraud_details=findings)
    assert res.decision == "query"
    assert "7.4" in res.policy_clauses
