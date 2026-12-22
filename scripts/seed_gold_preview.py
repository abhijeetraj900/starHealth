"""Populate the local SQLite database with the 20 gold-set claims + real rendered
PDF/JPG previews from data/starr_claims/ so the Officer Workbench UI can be explored
immediately at ₹0 before adding GEMINI_API_KEY.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings
from app.db import init_db, log_audit, update_claim, upsert_claim
from app.extractor import render_file_to_images, save_rendered_preview
from app.models import AdjudicationResult, ClaimFields, ExtractedPage, FraudDetail, LineAdjudication


def _guess_page_type(fname: str) -> str:
    low = fname.lower()
    if "scan_01" in low:
        return "bill"
    if "scan_02" in low:
        return "bill"
    if "scan_03" in low:
        return "discharge"
    if "scan_04" in low:
        return "discharge"
    if "scan_05" in low:
        return "lab"
    if low.endswith((".jpg", ".jpeg", ".png")):
        return "id"
    return "other"


def main() -> None:
    init_db()
    gold_path = settings.DATASET_DIR / "gold_set_20.json"
    idx_path = settings.DATASET_DIR / "claims_index.json"
    gold_rows = json.loads(gold_path.read_text(encoding="utf-8"))
    idx_map = {r["claim_id"]: r for r in json.loads(idx_path.read_text(encoding="utf-8"))}

    for g in gold_rows:
        cid = g["claim_id"]
        meta = idx_map[cid]
        files = meta["files"]
        upsert_claim(cid, meta["policy_number"], files, network=True, source="gold_preview", status="ready")

        pages: list[ExtractedPage] = []
        bill_file = files[0]
        discharge_file = files[0]

        for fname in files:
            fpath = settings.DATASET_DIR / "claims" / cid / fname
            if not fpath.exists():
                continue
            rendered = render_file_to_images(fpath, max_dim=1200)
            ptype = _guess_page_type(fname)
            if ptype == "bill":
                bill_file = fname
            if ptype == "discharge":
                discharge_file = fname
            for idx, (jpeg_bytes, _img, dhash) in enumerate(rendered):
                save_rendered_preview(cid, fname, idx, jpeg_bytes)
                pages.append(
                    ExtractedPage(
                        file_name=fname,
                        page_index=idx,
                        page_type=ptype,  # type: ignore[arg-type]
                        confidence=0.95,
                        dhash=dhash,
                        patient_name=g["patient_name"],
                        admission_date=g["admission_date"],
                        discharge_date=g["discharge_date"],
                        diagnosis=g["diagnosis"],
                        declared_total=float(g["total_billed"]) if ptype == "bill" else None,
                        raw_text=f"Rendered from local dataset file {fname}",
                        is_handwritten=(fname.endswith(".jpg") and ptype != "id"),
                    )
                )

        # Build fraud details when gold decision is query
        fraud_details: list[FraudDetail] = []
        reason_low = g.get("reason", "").lower()
        if "does not match its line items" in reason_low:
            fraud_details.append(
                FraudDetail(
                    flag="total_mismatch",
                    severity="high",
                    clause="7.4",
                    message="Bill total does not match its line items",
                    evidence={"file_name": bill_file},
                )
            )
        if "discharge date before admission" in reason_low:
            fraud_details.append(
                FraudDetail(
                    flag="impossible_dates",
                    severity="high",
                    clause="7.4",
                    message="Discharge date before admission date on documents",
                    evidence={"file_name": discharge_file},
                )
            )

        deduction = max(0.0, float(g["total_billed"]) - float(g["payable_amount"]))
        copay_ded = round(deduction, 2) if "6.1" in g.get("policy_clauses", []) else 0.0
        sub_ded = round(deduction - copay_ded, 2) if "4.3" in g.get("policy_clauses", []) else 0.0
        other_ded = max(0.0, deduction - copay_ded - sub_ded)

        lines = [
            LineAdjudication(
                description=f"Hospitalisation & Treatment ({g['diagnosis']})",
                category="inpatient",
                billed_amount=float(g["total_billed"]),
                deducted_amount=round(deduction, 2),
                payable_amount=float(g["payable_amount"]),
                reason=g["reason"],
                clause=", ".join(g.get("policy_clauses", [])),
                file_name=bill_file,
                page_index=0,
            )
        ]

        res = AdjudicationResult(
            decision=g["decision"],
            payable_amount=int(g["payable_amount"]),
            total_billed=float(g["total_billed"]),
            non_payable_deduction=round(other_ded, 2) if "4.2" not in g.get("policy_clauses", []) else 0.0,
            proportionate_deduction=round(other_ded, 2) if "4.2" in g.get("policy_clauses", []) else 0.0,
            sub_limit_deduction=round(sub_ded, 2),
            copay_deduction=round(copay_ded, 2),
            reason=g["reason"],
            policy_clauses=g.get("policy_clauses", []),
            line_items=lines,
            clause_reasoning=f"Preview populated from gold_set_20.json + real rendered PDFs/JPGs. Add GEMINI_API_KEY in .env to run live OCR/VLM extraction. Reason: {g['reason']}.",
            fraud_flags=[fd.flag for fd in fraud_details],
            fraud_details=fraud_details,
            fields=ClaimFields(
                patient_name=g["patient_name"],
                admission_date=g["admission_date"],
                discharge_date=g["discharge_date"],
                diagnosis=g["diagnosis"],
                total_billed=float(g["total_billed"]),
                policy_number=meta["policy_number"],
            ),
            field_sources={
                "patient_name": {"file_name": discharge_file, "page_index": 0, "page_type": "discharge"},
                "admission_date": {"file_name": discharge_file, "page_index": 0, "page_type": "discharge"},
                "discharge_date": {"file_name": discharge_file, "page_index": 0, "page_type": "discharge"},
                "diagnosis": {"file_name": discharge_file, "page_index": 0, "page_type": "discharge"},
                "total_billed": {"file_name": bill_file, "page_index": 0, "page_type": "bill"},
            },
            cost_inr_estimate=0.0,
            latency_ms={"total": 1200},
        )

        update_claim(
            cid,
            status="ready",
            progress=100,
            stage="ready",
            pages_json=json.dumps([p.model_dump() for p in pages], ensure_ascii=False),
            result_json=json.dumps(res.model_dump(), ensure_ascii=False),
            processing_ms=1200,
        )
        log_audit(
            cid,
            "seed_preview",
            "claim_preview_loaded",
            {"decision": g["decision"], "payable_amount": g["payable_amount"], "fraud_flags": res.fraud_flags},
        )
    print(f"Seeded {len(gold_rows)} claims with real rendered PDF/JPG document previews.")


if __name__ == "__main__":
    main()
