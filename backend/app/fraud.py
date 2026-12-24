from __future__ import annotations

import difflib
import re
from typing import Optional

from .db import find_other_bill_fingerprints
from .models import ClaimFields, ExtractedPage, FraudDetail, PolicyInfo
from .rules_engine import parse_date


def _norm_name(name: Optional[str]) -> str:
    if not name:
        return ""
    s = re.sub(r"\b(mr|mrs|ms|shri|smt|dr|late)\b\.?", "", name.lower())
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(s.split())


def _names_match(a: str, b: str) -> bool:
    na, nb = _norm_name(a), _norm_name(b)
    if not na or not nb:
        return True
    if na == nb:
        return True
    if na in nb or nb in na:
        return True
    if difflib.SequenceMatcher(None, na, nb).ratio() >= 0.80:
        return True
    # Also accept matching token sets (e.g., "Menon Geeta" vs "Geeta Menon")
    ta, tb = set(na.split()), set(nb.split())
    if ta and tb and len(ta & tb) >= min(len(ta), len(tb)):
        return True
    return False


def _hamming_hex(h1: str, h2: str) -> int:
    if not h1 or not h2 or len(h1) != len(h2):
        return 999
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except ValueError:
        return 999


def detect_fraud_and_quality(
    claim_id: str,
    pages: list[ExtractedPage],
    fields: ClaimFields,
    policy: Optional[PolicyInfo],
) -> list[FraudDetail]:
    """Deterministic fraud & document quality signals (Clause 7.4)."""
    findings: list[FraudDetail] = []
    seen_flags: set[str] = set()

    def add(flag: str, message: str, evidence: dict, severity: str = "high") -> None:
        if flag in seen_flags:
            return
        seen_flags.add(flag)
        findings.append(FraudDetail(flag=flag, severity=severity, clause="7.4", message=message, evidence=evidence))

    # 1. Impossible dates (on any individual page or merged claim fields)
    for p in pages:
        adm = parse_date(p.admission_date)
        dis = parse_date(p.discharge_date)
        if adm and dis and dis < adm:
            add(
                "impossible_dates",
                "Discharge date before admission date on documents",
                {"file_name": p.file_name, "admission_date": p.admission_date, "discharge_date": p.discharge_date},
            )
        if adm and p.bill_date:
            bd = parse_date(p.bill_date)
            if bd and bd < adm:
                add(
                    "impossible_dates",
                    "Bill date precedes admission date",
                    {"file_name": p.file_name, "bill_date": p.bill_date, "admission_date": p.admission_date},
                )
    adm_m = parse_date(fields.admission_date)
    dis_m = parse_date(fields.discharge_date)
    if adm_m and dis_m:
        if dis_m < adm_m:
            add(
                "impossible_dates",
                "Discharge date before admission date on documents",
                {"admission_date": fields.admission_date, "discharge_date": fields.discharge_date},
            )
        elif (dis_m - adm_m).days > 180:
            add(
                "impossible_dates",
                f"Unusually long stay ({(dis_m - adm_m).days} days) — verify dates",
                {"admission_date": fields.admission_date, "discharge_date": fields.discharge_date},
                severity="medium",
            )

    # 2. Bill total mismatch vs sum of line items
    bill_pages = [p for p in pages if p.page_type == "bill"]
    for bp in bill_pages:
        if bp.declared_total is not None and bp.line_items:
            line_sum = sum(float(li.amount) for li in bp.line_items)
            diff = abs(float(bp.declared_total) - line_sum)
            if diff > max(5.0, float(bp.declared_total) * 0.005):
                add(
                    "total_mismatch",
                    "Bill total does not match its line items",
                    {
                        "file_name": bp.file_name,
                        "declared_total": bp.declared_total,
                        "sum_of_lines": round(line_sum, 2),
                        "difference": round(diff, 2),
                    },
                )

    # 3. Duplicate bill across claims (exact sha256, near-duplicate dhash, or same bill_number + hospital)
    other_fps = find_other_bill_fingerprints(claim_id)
    for bp in bill_pages:
        for other in other_fps:
            same_sha = bp.sha256 and other.get("sha256") and bp.sha256 == other.get("sha256")
            dhash_dist = (
                _hamming_hex(bp.dhash, other.get("dhash", ""))
                if bp.dhash and other.get("dhash")
                else 999
            )
            same_total = (
                bp.declared_total is not None
                and other.get("declared_total") is not None
                and abs(float(bp.declared_total) - float(other.get("declared_total"))) <= 5.0
            )
            same_bill_date = (
                bp.bill_date
                and other.get("bill_date")
                and str(bp.bill_date).strip() == str(other.get("bill_date")).strip()
            )
            # Guard against white-page synthetic/template layout collisions:
            # only treat near-duplicate dhash as fraud when confirmed by matching total or bill date.
            near_dhash = dhash_dist == 0 or (dhash_dist <= 6 and (same_total or same_bill_date))
            same_bill_no = (
                bp.bill_number
                and other.get("bill_number")
                and bp.bill_number.strip().lower() == str(other.get("bill_number")).strip().lower()
                and len(bp.bill_number.strip()) >= 5
            )
            if same_sha or near_dhash or same_bill_no:
                reason = (
                    "identical file hash"
                    if same_sha
                    else "near-duplicate bill image"
                    if near_dhash
                    else f"duplicate bill number {bp.bill_number}"
                )
                add(
                    "duplicate_bill",
                    f"Duplicate bill detected ({reason}, matches {other['claim_id']})",
                    {
                        "file_name": bp.file_name,
                        "matched_claim_id": other["claim_id"],
                        "matched_file": other.get("file_name"),
                        "bill_number": bp.bill_number,
                    },
                )
                break

    # 4. Name or age mismatches across documents and against SOAP policy record
    names_seen: list[tuple[str, str]] = [(p.file_name, p.patient_name) for p in pages if p.patient_name]
    if policy and policy.member_name:
        ref_name = policy.member_name
        for fname, pname in names_seen:
            if not _names_match(ref_name, pname):
                add(
                    "name_age_mismatch",
                    f"Patient name '{pname}' on {fname} does not match policy member '{ref_name}'",
                    {"policy_name": ref_name, "document_name": pname, "file_name": fname},
                )
                break
    elif len(names_seen) >= 2:
        first_fname, first_name = names_seen[0]
        for fname, pname in names_seen[1:]:
            if not _names_match(first_name, pname):
                add(
                    "name_age_mismatch",
                    f"Patient name mismatch between {first_fname} ('{first_name}') and {fname} ('{pname}')",
                    {"name_a": first_name, "file_a": first_fname, "name_b": pname, "file_b": fname},
                )
                break

    ages_seen: list[tuple[str, int]] = [(p.file_name, p.age) for p in pages if p.age is not None and p.age > 0]
    if policy and policy.age and policy.age > 0:
        for fname, page_age in ages_seen:
            if abs(int(page_age) - int(policy.age)) > 2:
                add(
                    "name_age_mismatch",
                    f"Patient age {page_age} on {fname} does not match policy age {policy.age}",
                    {"policy_age": policy.age, "document_age": page_age, "file_name": fname},
                )
                break
    elif len(ages_seen) >= 2:
        first_fname, first_age = ages_seen[0]
        for fname, page_age in ages_seen[1:]:
            if abs(int(page_age) - int(first_age)) > 2:
                add(
                    "name_age_mismatch",
                    f"Patient age mismatch between {first_fname} ({first_age}) and {fname} ({page_age})",
                    {"age_a": first_age, "file_a": first_fname, "age_b": page_age, "file_b": fname},
                )
                break

    return findings
