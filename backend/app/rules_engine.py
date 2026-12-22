from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any, Optional

from .config import settings
from .models import (
    AdjudicationResult,
    ClaimFields,
    FraudDetail,
    LineAdjudication,
    LineItem,
    PolicyInfo,
)


def load_policies() -> dict[str, Any]:
    with open(settings.POLICIES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y-%m-%d").date()
        except ValueError:
            pass
    return None


def classify_line_category(description: str, existing_category: str = "other", non_payable_keywords: list[str] | None = None) -> str:
    desc = (description or "").lower().strip()
    kws = non_payable_keywords or []
    for kw in kws:
        if kw in desc:
            return "non_payable"
    # Normalize common hospital bill descriptions deterministically
    if re.search(r"\b(room\s*rent|bed\s*charge|icu\s*rent|ward\s*charge|accommodation)\b", desc):
        return "room_rent"
    if re.search(r"\b(nurs(ing|e))\b", desc):
        return "nursing"
    if re.search(r"\b(doctor\s*visit|physician|consultation|round\s*fee|rmo)\b", desc):
        return "doctor"
    if re.search(r"\b(surgeon|surgery\s*fee|operative\s*fee)\b", desc):
        return "surgeon"
    if re.search(r"\b(anaesth|anesth)\b", desc):
        return "anaesthetist"
    if re.search(r"\b(\bot\b|operation\s*theatre|theatre\s*charge|operating\s*room)\b", desc):
        return "ot"
    if re.search(r"\b(implant|lens|iol|stent|prosthesis)\b", desc):
        return "implants"
    if re.search(r"\b(pharm|medic|drug|injection|iv\s*fluid)\b", desc):
        return "pharmacy"
    if re.search(r"\b(consumable|disposable|syringe|cannula|cotton|bandage|dressing)\b", desc):
        return "consumables"
    if re.search(r"\b(diagnost|lab|patholog|x-?ray|mri|ct\s*scan|blood\s*test|ecg|usg|ultrasound|investigation)\b", desc):
        return "diagnostics"
    if existing_category in {
        "room_rent", "nursing", "doctor", "surgeon", "anaesthetist", "ot",
        "pharmacy", "implants", "consumables", "diagnostics", "non_payable",
    }:
        return existing_category
    return "other"


def _match_plan(plan_name: str, plans: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    norm = (plan_name or "").strip().lower()
    for name, cfg in plans.items():
        if name.lower() == norm:
            return name, cfg
    for name, cfg in plans.items():
        if "senior" in norm and "senior" in name.lower():
            return name, cfg
        if "family" in norm and "family" in name.lower():
            return name, cfg
        if "smart" in norm and "smart" in name.lower():
            return name, cfg
    # Safe default to Smart Health
    return "Starr Smart Health", plans["Starr Smart Health"]


def _months_between(start: date, end: date) -> float:
    return (end.year - start.year) * 12 + (end.month - start.month) + (end.day - start.day) / 30.4375


def _infer_room_rate(fields: ClaimFields, line_items: list[LineItem], non_payable_kws: list[str]) -> Optional[float]:
    if fields.room_rate_per_day and fields.room_rate_per_day > 0:
        return float(fields.room_rate_per_day)
    adm = parse_date(fields.admission_date)
    dis = parse_date(fields.discharge_date)
    days = fields.room_days
    if not days and adm and dis and dis > adm:
        days = (dis - adm).days
    if not days or days <= 0:
        days = 1
    room_total = sum(
        li.amount
        for li in line_items
        if classify_line_category(li.description, li.category, non_payable_kws) == "room_rent"
    )
    if room_total > 0:
        return room_total / days
    return None


def adjudicate_claim(
    fields: ClaimFields,
    line_items: list[LineItem],
    policy: Optional[PolicyInfo],
    fraud_details: Optional[list[FraudDetail]] = None,
    field_sources: Optional[dict[str, dict[str, Any]]] = None,
    cost_inr_estimate: float = 0.0,
    latency_ms: Optional[dict[str, int]] = None,
) -> AdjudicationResult:
    """Pure deterministic adjudication engine driven by policies.json.

    No LLM is invoked for any rupee calculation.
    """
    cfg = load_policies()
    common = cfg["common"]
    non_payable_kws: list[str] = common["non_payable_keywords"]
    prop_cats = set(common["proportionate_categories"])
    approve_ratio = float(common.get("approve_payout_ratio", 0.95))

    plan_name, plan_cfg = _match_plan(policy.plan if policy else "Starr Smart Health", cfg["plans"])
    clauses_map = plan_cfg["clauses"]
    sum_insured = float(policy.sum_insured) if policy and policy.sum_insured else 500000.0
    member_age = int(policy.age) if policy and policy.age else (fields.age or 40)
    policy_start = parse_date(policy.first_policy_start_date) if policy else None
    adm_date = parse_date(fields.admission_date)

    fraud_list = fraud_details or []
    fraud_flags = sorted({fd.flag for fd in fraud_list})
    cited_clauses: set[str] = set()
    reasons: list[str] = []

    # 1. Room rent limit (clause 4.1)
    if fields.is_icu:
        limit = (
            sum_insured * float(plan_cfg["room_rent_icu_value"])
            if plan_cfg["room_rent_icu_type"] == "pct_si"
            else float(plan_cfg["room_rent_icu_value"])
        )
    else:
        limit = (
            sum_insured * float(plan_cfg["room_rent_normal_value"])
            if plan_cfg["room_rent_normal_type"] == "pct_si"
            else float(plan_cfg["room_rent_normal_value"])
        )

    actual_room_rate = _infer_room_rate(fields, line_items, non_payable_kws)
    room_ratio = 1.0
    if actual_room_rate and actual_room_rate > limit:
        room_ratio = min(1.0, limit / actual_room_rate)
        cited_clauses.add(clauses_map["room_rent_limit"])
        cited_clauses.add(clauses_map["proportionate_deduction"])

    # 2. Check waiting periods (clauses 3.1 & 3.2)
    waiting_violation = False
    waiting_reason = ""
    diagnosis_lower = (fields.diagnosis or "").lower()
    if policy_start and adm_date:
        days_since_start = (adm_date - policy_start).days
        if days_since_start < int(common["initial_waiting_days"]) and not fields.is_accident:
            waiting_violation = True
            waiting_reason = (
                f"Initial {common['initial_waiting_days']}-day waiting period not completed "
                f"(clause {clauses_map['initial_waiting']})"
            )
            cited_clauses.add(clauses_map["initial_waiting"])
        else:
            months_since_start = _months_between(policy_start, adm_date)
            for cond in common["specific_waiting_conditions"]:
                if cond in diagnosis_lower and months_since_start < float(common["specific_waiting_months"]):
                    waiting_violation = True
                    waiting_reason = (
                        f"Specific {common['specific_waiting_months']}-month waiting period for {cond} "
                        f"not completed (clause {clauses_map['specific_waiting']})"
                    )
                    cited_clauses.add(clauses_map["specific_waiting"])
                    break

    # 3. Line-item adjudication: non-payables (5.1) + proportionate deduction (4.2)
    adjudicated_lines: list[LineAdjudication] = []
    sum_lines = 0.0
    non_payable_ded = 0.0
    prop_ded = 0.0
    running_after_line_rules = 0.0

    for item in line_items:
        billed = float(item.amount)
        sum_lines += billed
        cat = classify_line_category(item.description, item.category, non_payable_kws)

        if waiting_violation:
            adjudicated_lines.append(
                LineAdjudication(
                    description=item.description,
                    category=cat,
                    billed_amount=billed,
                    deducted_amount=billed,
                    payable_amount=0.0,
                    reason=waiting_reason,
                    clause=clauses_map["initial_waiting"]
                    if "Initial" in waiting_reason
                    else clauses_map["specific_waiting"],
                    file_name=item.file_name,
                    page_index=item.page_index,
                )
            )
            continue

        if cat == "non_payable":
            non_payable_ded += billed
            cited_clauses.add(clauses_map["non_payable"])
            adjudicated_lines.append(
                LineAdjudication(
                    description=item.description,
                    category=cat,
                    billed_amount=billed,
                    deducted_amount=billed,
                    payable_amount=0.0,
                    reason=f"Non-payable item excluded under clause {clauses_map['non_payable']}",
                    clause=clauses_map["non_payable"],
                    file_name=item.file_name,
                    page_index=item.page_index,
                )
            )
        elif cat in prop_cats and room_ratio < 1.0:
            payable_line = billed * room_ratio
            ded_line = billed - payable_line
            prop_ded += ded_line
            running_after_line_rules += payable_line
            pct = round(room_ratio * 100, 1)
            adjudicated_lines.append(
                LineAdjudication(
                    description=item.description,
                    category=cat,
                    billed_amount=billed,
                    deducted_amount=round(ded_line, 2),
                    payable_amount=round(payable_line, 2),
                    reason=(
                        f"Proportionate deduction ({pct}% allowed; room ₹{actual_room_rate:,.0f}/day "
                        f"> limit ₹{limit:,.0f}/day, clauses {clauses_map['room_rent_limit']}, {clauses_map['proportionate_deduction']})"
                    ),
                    clause=clauses_map["proportionate_deduction"],
                    file_name=item.file_name,
                    page_index=item.page_index,
                )
            )
        else:
            running_after_line_rules += billed
            adjudicated_lines.append(
                LineAdjudication(
                    description=item.description,
                    category=cat,
                    billed_amount=billed,
                    deducted_amount=0.0,
                    payable_amount=billed,
                    reason="Payable as per policy (clause 2.1)"
                    if cat not in prop_cats
                    else "Within room rent limit (clause 4.1)",
                    clause="2.1",
                    file_name=item.file_name,
                    page_index=item.page_index,
                )
            )

    total_billed = float(fields.total_billed) if fields.total_billed and fields.total_billed > 0 else sum_lines
    # If no line items were extracted but billed total exists, initialize base from total_billed
    if not line_items and not waiting_violation:
        running_after_line_rules = total_billed

    # Ensure clause 5.1 is cited when there are non-payable items or default policy baseline
    if non_payable_ded > 0 or not waiting_violation:
        cited_clauses.add(clauses_map["non_payable"])

    if waiting_violation:
        payable = 0.0
        sub_limit_ded = 0.0
        copay_ded = 0.0
        copay_pct = 0.0
        si_cap_ded = 0.0
        reasons.append(waiting_reason)
    else:
        payable = running_after_line_rules

        # 4. Cataract sub-limit (clause 4.3) — applied AFTER other deductions
        sub_limit_ded = 0.0
        if "cataract" in diagnosis_lower:
            cat_limit = float(plan_cfg["cataract_sub_limit"])
            if payable > cat_limit:
                sub_limit_ded = payable - cat_limit
                payable = cat_limit
                cited_clauses.add(clauses_map["cataract_sub_limit"])
                reasons.append(
                    f"Cataract sub-limit INR {int(cat_limit):,} (clause {clauses_map['cataract_sub_limit']})"
                )

        # 5. Co-pay (clause 6.1) — applied AFTER all other deductions & sub-limits
        copay_pct = 0.0
        copay_ded = 0.0
        min_age = plan_cfg.get("copay_min_age")
        if plan_cfg["copay_percent"] > 0 and (min_age is None or member_age >= int(min_age)):
            copay_pct = float(plan_cfg["copay_percent"])
            copay_ded = payable * copay_pct
            payable = payable - copay_ded
            cited_clauses.add(clauses_map["copay"])
            reasons.append(
                f"Co-pay {int(round(copay_pct * 100))}% (clause {clauses_map['copay']})"
            )

        # 6. Sum insured cap (clause 1.3)
        si_cap_ded = 0.0
        if payable > sum_insured:
            si_cap_ded = payable - sum_insured
            payable = sum_insured
            cited_clauses.add("1.3")
            reasons.append(f"Capped at sum insured INR {int(sum_insured):,} (clause 1.3)")

    # Round final payable amount to nearest rupee (matching gold set convention)
    payable_int = int(round(max(0.0, payable)))

    # 7. Decision & fraud override (clause 7.4)
    fraud_messages = [f"{fd.message} (clause {fd.clause})" for fd in fraud_list]
    if fraud_list:
        decision = "query"
        cited_clauses.add(clauses_map["fraud"])
        reason_text = "; ".join(fraud_messages + (reasons or ["Payable as per policy"]))
    elif waiting_violation or payable_int == 0:
        decision = "reject"
        reason_text = "; ".join(reasons) if reasons else "Not payable under policy terms"
    elif total_billed > 0 and (payable_int / total_billed) >= approve_ratio and not reasons:
        decision = "approve"
        reason_text = "Payable as per policy"
    else:
        decision = "partial"
        reason_text = "; ".join(reasons) if reasons else "Payable as per policy"

    # Update fields total_billed cleanly
    fields_out = fields.model_copy(update={"total_billed": round(total_billed, 2)})

    return AdjudicationResult(
        decision=decision,
        payable_amount=payable_int,
        total_billed=round(total_billed, 2),
        non_payable_deduction=round(non_payable_ded, 2),
        proportionate_deduction=round(prop_ded, 2),
        room_rent_limit_per_day=round(limit, 2),
        room_rent_ratio=round(room_ratio, 4),
        sub_limit_deduction=round(sub_limit_ded, 2),
        copay_deduction=round(copay_ded, 2),
        copay_percent=copay_pct,
        waiting_period_violation=waiting_violation,
        sum_insured_cap_deduction=round(si_cap_ded, 2),
        reason=reason_text,
        policy_clauses=sorted(cited_clauses),
        line_items=adjudicated_lines,
        clause_reasoning=(
            f"Plan: {plan_name} (SI ₹{int(sum_insured):,}, age {member_age}). "
            f"Room limit ₹{int(limit):,}/day"
            + (f", actual ₹{int(round(actual_room_rate)):,}/day (ratio {room_ratio:.2%}). " if actual_room_rate else ". ")
            + f"Non-payables deducted: ₹{round(non_payable_ded):,}. "
            + f"Proportionate deduction: ₹{round(prop_ded):,}. "
            + f"Sub-limit deduction: ₹{round(sub_limit_ded):,}. "
            + f"Co-pay: ₹{round(copay_ded):,} ({int(round(copay_pct * 100))}%)."
        ),
        fraud_flags=fraud_flags,
        fraud_details=fraud_list,
        fields=fields_out,
        field_sources=field_sources or {},
        cost_inr_estimate=round(cost_inr_estimate, 4),
        latency_ms=latency_ms or {},
    )
