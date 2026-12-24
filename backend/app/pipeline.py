from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from .config import settings
from .db import (
    get_claim,
    list_unfinished_claims,
    log_audit,
    replace_bill_fingerprints,
    update_claim,
)
from .extractor import estimate_cost_inr, extract_file_pages
from .fraud import detect_fraud_and_quality
from .models import ClaimFields, ExtractedPage, LineItem, PolicyInfo
from .rules_engine import adjudicate_claim
from .soap_client import SoapError, soap_client

_QUEUE: asyncio.Queue[str] = asyncio.Queue()
_WORKER_TASK: Optional[asyncio.Task] = None


def _pick_field(
    pages: list[ExtractedPage],
    attr: str,
    preferred_types: tuple[str, ...],
) -> tuple[Any, Optional[dict[str, Any]]]:
    for ptype in preferred_types:
        for p in pages:
            if p.page_type == ptype:
                val = getattr(p, attr, None)
                if val not in (None, "", 0):
                    return val, {"file_name": p.file_name, "page_index": p.page_index, "page_type": p.page_type}
    for p in pages:
        val = getattr(p, attr, None)
        if val not in (None, "", 0):
            return val, {"file_name": p.file_name, "page_index": p.page_index, "page_type": p.page_type}
    return None, None


def merge_extracted_pages(pages: list[ExtractedPage], default_policy_number: str) -> tuple[ClaimFields, list[LineItem], dict[str, dict[str, Any]]]:
    sources: dict[str, dict[str, Any]] = {}

    patient_name, src = _pick_field(pages, "patient_name", ("discharge", "bill", "id", "prescription", "lab"))
    if src:
        sources["patient_name"] = src

    admission_date, src = _pick_field(pages, "admission_date", ("discharge", "bill"))
    if src:
        sources["admission_date"] = src

    discharge_date, src = _pick_field(pages, "discharge_date", ("discharge", "bill"))
    if src:
        sources["discharge_date"] = src

    diagnosis, src = _pick_field(pages, "diagnosis", ("discharge", "prescription", "bill"))
    if src:
        sources["diagnosis"] = src

    hospital_name, src = _pick_field(pages, "hospital_name", ("bill", "discharge", "prescription"))
    if src:
        sources["hospital_name"] = src

    policy_number, src = _pick_field(pages, "policy_number", ("id", "bill", "discharge"))
    if src:
        sources["policy_number"] = src

    age, src = _pick_field(pages, "age", ("discharge", "bill", "id"))
    if src:
        sources["age"] = src

    room_rate, src = _pick_field(pages, "room_rate_per_day", ("bill",))
    if src:
        sources["room_rate_per_day"] = src

    room_days, _ = _pick_field(pages, "room_days", ("bill",))
    is_icu = any(p.is_icu for p in pages)
    is_accident = any(p.is_accident for p in pages)

    # Prefer bill pages for line items; de-duplicate exact duplicate bill page hashes inside the same claim
    bill_pages = [p for p in pages if p.page_type == "bill"]
    line_items: list[LineItem] = []
    seen_bill_shas: set[str] = set()
    declared_total = 0.0
    total_src: Optional[dict[str, Any]] = None

    for bp in bill_pages:
        if bp.sha256 and bp.sha256 in seen_bill_shas:
            continue
        if bp.sha256:
            seen_bill_shas.add(bp.sha256)
        line_items.extend(bp.line_items)
        if bp.declared_total is not None and bp.declared_total > declared_total:
            declared_total = float(bp.declared_total)
            total_src = {"file_name": bp.file_name, "page_index": bp.page_index, "page_type": bp.page_type}

    if total_src:
        sources["total_billed"] = total_src

    total_billed = declared_total if declared_total > 0 else sum(li.amount for li in line_items)

    # Clean diagnosis text (strip ICD code like "(A90)")
    clean_diag = re.sub(r"\s*\([A-Z]\d{2}(?:\.\d+)?\)\s*$", "", str(diagnosis)).strip() if diagnosis else None

    fields = ClaimFields(
        patient_name=patient_name,
        admission_date=admission_date,
        discharge_date=discharge_date,
        diagnosis=clean_diag,
        total_billed=round(float(total_billed), 2),
        policy_number=policy_number or default_policy_number,
        hospital_name=hospital_name,
        age=int(age) if age else None,
        room_rate_per_day=float(room_rate) if room_rate else None,
        room_days=int(room_days) if room_days else None,
        is_icu=is_icu,
        is_accident=is_accident,
    )
    return fields, line_items, sources


async def _download_if_url(claim_id: str, file_ref: str, idx: int) -> Path:
    claim_dir = settings.STORAGE_DIR / claim_id
    claim_dir.mkdir(parents=True, exist_ok=True)

    if file_ref.startswith(("http://", "https://")):
        raw_name = file_ref.split("?")[0].rstrip("/").split("/")[-1] or f"file_{idx}.bin"
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_name)
        dest = claim_dir / safe_name
        if not dest.exists():
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                resp = await client.get(file_ref)
                resp.raise_for_status()
                dest.write_bytes(resp.content)
        return dest

    p = Path(file_ref)
    if p.exists():
        return p
    local_in_claim = claim_dir / file_ref
    if local_in_claim.exists():
        return local_in_claim
    dataset_path = settings.DATASET_DIR / "claims" / claim_id / file_ref
    if dataset_path.exists():
        return dataset_path
    raise FileNotFoundError(f"Claim file not found: {file_ref}")


async def process_claim(claim_id: str) -> None:
    claim = get_claim(claim_id)
    if not claim:
        return

    t_start = time.time()
    latency_ms: dict[str, int] = {}
    attempts = int(claim.get("attempts", 0)) + 1
    update_claim(claim_id, status="processing", progress=10, stage="downloading", attempts=attempts, error=None)
    log_audit(claim_id, "pipeline", "processing_started", {"attempt": attempts, "files": len(claim["files"])})

    try:
        # 1. Resolve / download files
        t0 = time.time()
        local_paths: list[Path] = []
        for idx, fref in enumerate(claim["files"]):
            local_paths.append(await _download_if_url(claim_id, fref, idx))
        latency_ms["download"] = int((time.time() - t0) * 1000)

        # 2. Fetch policy from SOAP core in parallel with OCR/VLM extraction!
        t_soap = time.time()
        soap_task = asyncio.create_task(_safe_get_policy(claim["policy_number"], claim_id))

        update_claim(claim_id, progress=30, stage="extracting")
        t_ext = time.time()
        all_pages: list[ExtractedPage] = []
        total_in = 0
        total_out = 0
        for idx, lp in enumerate(local_paths):
            update_claim(claim_id, stage=f"extracting {idx + 1}/{len(local_paths)}: {lp.name}")
            print(f"[pipeline] {claim_id} extracting {idx + 1}/{len(local_paths)}: {lp.name}", flush=True)
            t_f = time.time()
            extracted = await extract_file_pages(claim_id, lp)
            print(f"[pipeline] {claim_id} finished {lp.name} in {time.time() - t_f:.2f}s", flush=True)
            all_pages.extend(extracted)
            for ep in extracted:
                total_in += ep.tokens_in
                total_out += ep.tokens_out
            prog = 30 + int(((idx + 1) / max(1, len(local_paths))) * 45)
            update_claim(claim_id, progress=min(75, prog), stage="extracting")
        latency_ms["extraction"] = int((time.time() - t_ext) * 1000)

        policy = await soap_task
        latency_ms["soap_get_policy"] = int((time.time() - t_soap) * 1000)

        # 3. Merge pages & run fraud checks
        update_claim(claim_id, progress=82, stage="fraud_checks")
        t_fraud = time.time()
        fields, line_items, sources = merge_extracted_pages(all_pages, claim["policy_number"])
        fraud_details = detect_fraud_and_quality(claim_id, all_pages, fields, policy)

        # Persist bill fingerprints for cross-claim duplicate detection
        fps = [
            {
                "file_name": p.file_name,
                "page_index": p.page_index,
                "sha256": p.sha256,
                "dhash": p.dhash,
                "bill_number": p.bill_number,
                "hospital_name": p.hospital_name,
                "bill_date": p.bill_date,
                "declared_total": p.declared_total,
            }
            for p in all_pages
            if p.page_type == "bill"
        ]
        replace_bill_fingerprints(claim_id, fps)
        latency_ms["fraud_checks"] = int((time.time() - t_fraud) * 1000)

        # 4. Deterministic adjudication
        update_claim(claim_id, progress=92, stage="adjudicating")
        t_adj = time.time()
        cost_inr = estimate_cost_inr(total_in, total_out)
        result = adjudicate_claim(
            fields=fields,
            line_items=line_items,
            policy=policy,
            fraud_details=fraud_details,
            field_sources=sources,
            cost_inr_estimate=cost_inr,
            latency_ms=latency_ms,
        )
        latency_ms["adjudication"] = int((time.time() - t_adj) * 1000)
        total_ms = int((time.time() - t_start) * 1000)
        result.latency_ms = {**latency_ms, "total": total_ms}

        update_claim(
            claim_id,
            status="ready",
            progress=100,
            stage="ready",
            pages_json=json.dumps([p.model_dump() for p in all_pages], ensure_ascii=False),
            policy_json=json.dumps(policy.model_dump(), ensure_ascii=False) if policy else None,
            result_json=json.dumps(result.model_dump(), ensure_ascii=False),
            cost_inr_estimate=round(cost_inr, 4),
            tokens_in=total_in,
            tokens_out=total_out,
            processing_ms=total_ms,
        )
        log_audit(
            claim_id,
            "pipeline",
            "adjudication_complete",
            {
                "decision": result.decision,
                "payable_amount": result.payable_amount,
                "total_billed": result.total_billed,
                "fraud_flags": result.fraud_flags,
                "policy_clauses": result.policy_clauses,
                "cost_inr_estimate": round(cost_inr, 4),
                "total_ms": total_ms,
            },
        )
    except Exception as exc:
        err_msg = str(exc)
        if attempts < 3:
            update_claim(claim_id, status="queued", progress=0, stage="retrying", error=err_msg)
            log_audit(claim_id, "pipeline", "retry_scheduled", {"attempt": attempts, "error": err_msg})
            await asyncio.sleep(1.5 * attempts)
            await _QUEUE.put(claim_id)
        else:
            update_claim(claim_id, status="failed", progress=100, stage="failed", error=err_msg)
            log_audit(claim_id, "pipeline", "processing_failed", {"attempt": attempts, "error": err_msg})


async def _safe_get_policy(policy_number: str, claim_id: str) -> Optional[PolicyInfo]:
    try:
        return await soap_client.get_policy(policy_number, claim_id=claim_id)
    except SoapError as exc:
        log_audit(claim_id, "soap_client", "soap_get_policy_failed", {"policy_number": policy_number, "error": str(exc)})
        return None
    except Exception as exc:
        log_audit(claim_id, "soap_client", "soap_get_policy_failed", {"policy_number": policy_number, "error": str(exc)})
        return None


async def enqueue_claim(claim_id: str) -> None:
    await _QUEUE.put(claim_id)


async def _worker_loop() -> None:
    while True:
        claim_id = await _QUEUE.get()
        try:
            await process_claim(claim_id)
        finally:
            _QUEUE.task_done()


async def start_worker() -> None:
    global _WORKER_TASK
    if _WORKER_TASK is not None and not _WORKER_TASK.done():
        return
    # Re-queue any unfinished jobs after restart
    for row in list_unfinished_claims():
        await _QUEUE.put(row["claim_id"])
    _WORKER_TASK = asyncio.create_task(_worker_loop())


async def stop_worker() -> None:
    global _WORKER_TASK
    if _WORKER_TASK is not None:
        _WORKER_TASK.cancel()
        try:
            await _WORKER_TASK
        except asyncio.CancelledError:
            pass
        _WORKER_TASK = None
