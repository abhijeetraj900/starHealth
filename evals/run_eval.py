from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings
from app.db import init_db
from app.extractor import estimate_cost_inr, extract_file_pages
from app.fraud import detect_fraud_and_quality
from app.pipeline import merge_extracted_pages
from app.rules_engine import adjudicate_claim
from app.soap_client import soap_client


def _norm(val: Any) -> str:
    return str(val or "").strip().lower()


def _field_score(pred: Any, gold: Any, numeric: bool = False) -> tuple[int, int, int]:
    """Return (tp, fp, fn) for a single field."""
    if numeric:
        p = float(pred or 0)
        g = float(gold or 0)
        if abs(p - g) <= max(10.0, g * 0.01):
            return (1, 0, 0)
        return (0, 1, 1)
    p, g = _norm(pred), _norm(gold)
    if not p and not g:
        return (0, 0, 0)
    if p == g or (g and g in p) or (p and p in g):
        return (1, 0, 0)
    return (0, 1 if p else 0, 1 if g else 0)


async def run_eval(limit: int = 20) -> dict[str, Any]:
    init_db()
    gold_path = settings.DATASET_DIR / "gold_set_20.json"
    idx_path = settings.DATASET_DIR / "claims_index.json"
    gold_rows = json.loads(gold_path.read_text(encoding="utf-8"))[:limit]
    idx_map = {r["claim_id"]: r for r in json.loads(idx_path.read_text(encoding="utf-8"))}

    field_counts = {
        k: [0, 0, 0] for k in ("patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed")
    }
    decision_correct = 0
    abs_errors: list[float] = []
    latencies_ms: list[int] = []
    costs_inr: list[float] = []
    per_claim: list[dict[str, Any]] = []

    for g in gold_rows:
        cid = g["claim_id"]
        meta = idx_map[cid]
        t0 = time.time()
        pages = []
        tin = tout = 0
        for fname in meta["files"]:
            fpath = settings.DATASET_DIR / "claims" / cid / fname
            extracted = await extract_file_pages(cid, fpath)
            pages.extend(extracted)
            for ep in extracted:
                tin += ep.tokens_in
                tout += ep.tokens_out
        policy = None
        try:
            policy = await soap_client.get_policy(meta["policy_number"], claim_id=cid)
        except Exception:
            policy = None

        fields, line_items, sources = merge_extracted_pages(pages, meta["policy_number"])
        fraud_details = detect_fraud_and_quality(cid, pages, fields, policy)
        cost = estimate_cost_inr(tin, tout)
        res = adjudicate_claim(fields, line_items, policy, fraud_details, sources, cost_inr_estimate=cost)
        elapsed_ms = int((time.time() - t0) * 1000)

        latencies_ms.append(elapsed_ms)
        costs_inr.append(cost)
        if res.decision == g["decision"]:
            decision_correct += 1
        err = abs(res.payable_amount - g["payable_amount"])
        abs_errors.append(err)

        for k in field_counts:
            tp, fp, fn = _field_score(getattr(res.fields, k), g.get(k), numeric=(k == "total_billed"))
            field_counts[k][0] += tp
            field_counts[k][1] += fp
            field_counts[k][2] += fn

        per_claim.append(
            {
                "claim_id": cid,
                "gold_decision": g["decision"],
                "pred_decision": res.decision,
                "gold_payable": g["payable_amount"],
                "pred_payable": res.payable_amount,
                "payable_error": err,
                "fraud_flags": res.fraud_flags,
                "latency_ms": elapsed_ms,
                "cost_inr_estimate": round(cost, 4),
            }
        )

    f1_by_field = {}
    for k, (tp, fp, fn) in field_counts.items():
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        f1_by_field[k] = round(f1, 4)

    summary = {
        "claims_evaluated": len(gold_rows),
        "decision_accuracy": round(decision_correct / max(1, len(gold_rows)), 4),
        "payable_mae_inr": round(sum(abs_errors) / max(1, len(abs_errors)), 2),
        "payable_exact_match_rate": round(sum(1 for e in abs_errors if e <= 5) / max(1, len(abs_errors)), 4),
        "field_f1": f1_by_field,
        "macro_field_f1": round(sum(f1_by_field.values()) / max(1, len(f1_by_field)), 4),
        "avg_latency_ms": round(sum(latencies_ms) / max(1, len(latencies_ms))),
        "avg_estimated_cost_inr": round(sum(costs_inr) / max(1, len(costs_inr)), 4),
        "actual_dev_cost_inr": 0.0,
        "per_claim": per_claim,
    }

    out_dir = ROOT / "evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest_eval.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    result = asyncio.run(run_eval(limit=n))
    print(json.dumps({k: v for k, v in result.items() if k != "per_claim"}, indent=2))
