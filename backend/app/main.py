from __future__ import annotations

import json
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import (
    get_claim,
    init_db,
    list_audit_logs,
    list_claims,
    log_audit,
    update_claim,
    upsert_claim,
)
from .extractor import answer_claim_question
from .models import ChatRequest, EvalClaimRequest, OverrideRequest
from .pipeline import enqueue_claim, start_worker, stop_worker
from .soap_client import SoapError, soap_client


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    await start_worker()
    yield
    await stop_worker()


app = FastAPI(
    title="Starr Health Claims Copilot",
    version="1.0.0",
    description="Async claims ingestion, deterministic adjudication, fraud detection, SOAP core adapter, and officer workbench.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "eval_hook_enabled": settings.ENABLE_EVAL_HOOK,
        "extractor_provider": settings.EXTRACTOR_PROVIDER,
        "gemini_key_configured": bool(settings.GEMINI_API_KEY),
        "gemini_model": settings.GEMINI_MODEL,
        "soap": soap_client.session_info(),
    }


# ---------------------------------------------------------------------------
# Automated grader test hook (keep exact contract!)
# ---------------------------------------------------------------------------
@app.post("/api/eval/claims")
async def eval_submit_claim(payload: EvalClaimRequest, request: Request) -> dict[str, str]:
    if not settings.ENABLE_EVAL_HOOK:
        raise HTTPException(status_code=403, detail="Eval hook disabled (set ENABLE_EVAL_HOOK=true)")

    upsert_claim(
        claim_id=payload.claim_id,
        policy_number=payload.policy_number,
        files=payload.files,
        network=payload.network,
        source="eval_hook",
        status="queued",
    )
    log_audit(
        payload.claim_id,
        "eval_hook",
        "claim_queued",
        {"policy_number": payload.policy_number, "files": payload.files, "network": payload.network},
    )
    await enqueue_claim(payload.claim_id)
    base = str(request.base_url).rstrip("/")
    return {"status_url": f"{base}/api/eval/claims/{payload.claim_id}"}


@app.get("/api/eval/claims/{claim_id}")
async def eval_get_claim_status(claim_id: str) -> dict[str, Any]:
    if not settings.ENABLE_EVAL_HOOK:
        raise HTTPException(status_code=403, detail="Eval hook disabled (set ENABLE_EVAL_HOOK=true)")

    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

    status = claim["status"]
    if status != "ready" or not claim.get("result"):
        resp: dict[str, Any] = {"status": status, "result": None}
        if claim.get("error"):
            resp["error"] = claim["error"]
        return resp

    res = claim["result"]
    f = res.get("fields", {})
    return {
        "status": "ready",
        "result": {
            "decision": claim.get("final_decision") or res.get("decision"),
            "payable_amount": claim.get("final_payable_amount")
            if claim.get("final_payable_amount") is not None
            else res.get("payable_amount"),
            "fields": {
                "patient_name": f.get("patient_name"),
                "admission_date": f.get("admission_date"),
                "discharge_date": f.get("discharge_date"),
                "diagnosis": f.get("diagnosis"),
                "total_billed": f.get("total_billed"),
            },
            "fraud_flags": res.get("fraud_flags", []),
        },
    }


# ---------------------------------------------------------------------------
# Officer Workbench API
# ---------------------------------------------------------------------------
@app.get("/api/claims")
async def api_list_claims(limit: int = Query(200, ge=1, le=500)) -> list[dict[str, Any]]:
    return list_claims(limit=limit)


@app.get("/api/claims/{claim_id}")
async def api_get_claim(claim_id: str) -> dict[str, Any]:
    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    claim["audit_logs"] = list_audit_logs(claim_id=claim_id, limit=100)
    return claim


@app.post("/api/claims/upload")
async def api_upload_claim(
    policy_number: str = Form(...),
    claim_id: Optional[str] = Form(None),
    network: bool = Form(True),
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    cid = (claim_id or f"CLM-{uuid.uuid4().hex[:6].upper()}").strip()
    claim_dir = settings.STORAGE_DIR / cid
    claim_dir.mkdir(parents=True, exist_ok=True)

    saved_names: list[str] = []
    for f in files:
        raw_name = f.filename or f"upload_{len(saved_names)}.bin"
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_name)
        dest = claim_dir / safe_name
        dest.write_bytes(await f.read())
        saved_names.append(safe_name)

    upsert_claim(cid, policy_number.strip(), saved_names, network=network, source="upload", status="queued")
    log_audit(cid, settings.DEFAULT_OFFICER_NAME, "claim_uploaded", {"policy_number": policy_number, "files": saved_names})
    await enqueue_claim(cid)
    return {"claim_id": cid, "status": "queued", "files": saved_names}


@app.post("/api/claims/seed-sample")
async def api_seed_sample(count: int = Query(5, ge=1, le=20)) -> dict[str, Any]:
    index_path = settings.DATASET_DIR / "claims_index.json"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Local dataset not found at data/starr_claims/claims_index.json")
    entries = json.loads(index_path.read_text(encoding="utf-8"))[:count]
    queued = []
    for e in entries:
        cid = e["claim_id"]
        upsert_claim(cid, e["policy_number"], e["files"], network=True, source="dataset_seed", status="queued")
        log_audit(cid, "system", "claim_seeded", {"policy_number": e["policy_number"], "files": e["files"]})
        await enqueue_claim(cid)
        queued.append(cid)
    return {"queued": queued, "count": len(queued)}


@app.post("/api/claims/{claim_id}/override")
async def api_override_claim(claim_id: str, req: OverrideRequest) -> dict[str, Any]:
    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    if not req.reason.strip():
        raise HTTPException(status_code=400, detail="A reason is required for every decision or override")

    res = claim.get("result") or {}
    prev_decision = claim.get("final_decision") or res.get("decision")
    prev_payable = (
        claim.get("final_payable_amount")
        if claim.get("final_payable_amount") is not None
        else res.get("payable_amount")
    )

    from .db import utc_now

    update_claim(
        claim_id,
        final_decision=req.decision,
        final_payable_amount=float(req.payable_amount),
        override_reason=req.reason.strip(),
        reviewed_by=req.officer_name.strip() or settings.DEFAULT_OFFICER_NAME,
        reviewed_at=utc_now(),
    )
    log_audit(
        claim_id,
        req.officer_name.strip() or settings.DEFAULT_OFFICER_NAME,
        "officer_decision_override" if prev_decision != req.decision or prev_payable != req.payable_amount else "officer_decision_approved",
        {
            "previous_decision": prev_decision,
            "previous_payable_amount": prev_payable,
            "new_decision": req.decision,
            "new_payable_amount": req.payable_amount,
            "reason": req.reason.strip(),
        },
    )
    return get_claim(claim_id) or {}


@app.post("/api/claims/{claim_id}/sync-soap")
async def api_sync_soap(claim_id: str) -> dict[str, Any]:
    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    res = claim.get("result") or {}
    decision = claim.get("final_decision") or res.get("decision")
    payable = (
        claim.get("final_payable_amount")
        if claim.get("final_payable_amount") is not None
        else res.get("payable_amount")
    )
    if not decision or payable is None:
        raise HTTPException(status_code=400, detail="Claim has no decision to sync yet")

    remarks = claim.get("override_reason") or res.get("reason") or "Adjudicated by Starr Claims Copilot"
    try:
        soap_res = await soap_client.submit_claim_decision(
            claim_id=claim_id,
            decision=decision,
            payable_amount=float(payable),
            remarks=remarks,
        )
        update_claim(
            claim_id,
            soap_reference_number=soap_res["reference_number"],
            soap_status=soap_res["status"],
            soap_request_id=soap_res["request_id"],
        )
        return soap_res
    except SoapError as exc:
        raise HTTPException(status_code=502, detail=f"SOAP error: {exc}") from exc


@app.post("/api/claims/{claim_id}/reconcile-soap")
async def api_reconcile_soap(claim_id: str) -> dict[str, Any]:
    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    try:
        status_res = await soap_client.get_claim_status(claim_id)
        if status_res.get("status"):
            update_claim(
                claim_id,
                soap_status=status_res["status"],
                soap_reference_number=status_res.get("reference_number") or claim.get("soap_reference_number"),
            )
        return status_res
    except SoapError as exc:
        raise HTTPException(status_code=502, detail=f"SOAP error: {exc}") from exc


@app.post("/api/claims/{claim_id}/chat")
async def api_claim_chat(claim_id: str, req: ChatRequest) -> dict[str, Any]:
    claim = get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    ans = await answer_claim_question(claim, req.question.strip())
    log_audit(claim_id, settings.DEFAULT_OFFICER_NAME, "officer_chat_query", {"question": req.question.strip()})
    return ans


@app.get("/api/claims/{claim_id}/pages/{file_name}/{page_index}")
async def api_get_page_image(claim_id: str, file_name: str, page_index: int):
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file_name)
    img_path = settings.CACHE_DIR / "renders" / claim_id / f"{safe_name}_p{page_index}.jpg"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail="Rendered page image not found")
    return FileResponse(str(img_path), media_type="image/jpeg")


@app.get("/api/audit")
async def api_list_audit(
    claim_id: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
) -> list[dict[str, Any]]:
    return list_audit_logs(claim_id=claim_id, limit=limit)


@app.get("/api/metrics")
async def api_metrics() -> dict[str, Any]:
    claims = list_claims(limit=500)
    total = len(claims)
    by_status: dict[str, int] = {}
    by_decision: dict[str, int] = {}
    flagged = 0
    overridden = 0
    synced = 0
    proc_times: list[int] = []
    costs: list[float] = []

    for c in claims:
        st = c.get("status", "unknown")
        by_status[st] = by_status.get(st, 0) + 1
        res = c.get("result") or {}
        dec = c.get("final_decision") or res.get("decision")
        if dec:
            by_decision[dec] = by_decision.get(dec, 0) + 1
        if res.get("fraud_flags"):
            flagged += 1
        if c.get("reviewed_at"):
            overridden += 1
        if c.get("soap_reference_number"):
            synced += 1
        if c.get("processing_ms"):
            proc_times.append(int(c["processing_ms"]))
        if c.get("cost_inr_estimate"):
            costs.append(float(c["cost_inr_estimate"]))

    avg_ms = round(sum(proc_times) / len(proc_times)) if proc_times else 0
    avg_cost = round(sum(costs) / len(costs), 4) if costs else 0.0
    return {
        "total_claims": total,
        "by_status": by_status,
        "by_decision": by_decision,
        "flagged_claims": flagged,
        "reviewed_claims": overridden,
        "soap_synced_claims": synced,
        "avg_processing_ms": avg_ms,
        "avg_cost_inr_estimate": avg_cost,
        "baseline_turnaround_days": 4.0,
        "target_turnaround_hours": 4.0,
        "soap": soap_client.session_info(),
    }


@app.get("/api/evals/summary")
async def api_evals_summary() -> dict[str, Any]:
    eval_path = settings.BASE_DIR / "evals" / "latest_eval.json"
    if not eval_path.exists():
        return {"available": False, "message": "Run `python evals/run_eval.py` to generate eval metrics."}
    return {"available": True, **json.loads(eval_path.read_text(encoding="utf-8"))}


# ---------------------------------------------------------------------------
# Serve built React SPA (single-container ₹0 deployment!)
# ---------------------------------------------------------------------------
if settings.FRONTEND_DIST_DIR.exists():
    assets_dir = settings.FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = settings.FRONTEND_DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        index_file = settings.FRONTEND_DIST_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse({"status": "frontend_not_built", "api_docs": "/docs"})
