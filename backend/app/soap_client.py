from __future__ import annotations

import asyncio
import hashlib
import random
import time
import xml.etree.ElementTree as ET
from typing import Any, Optional
from xml.sax.saxutils import escape

import httpx

from .config import settings
from .db import get_soap_submission, log_audit, save_soap_submission
from .models import PolicyInfo


class SoapError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _find_text(root: ET.Element, local_name: str, default: str = "") -> str:
    for el in root.iter():
        if _strip_ns(el.tag) == local_name and el.text is not None:
            return el.text.strip()
    return default


def _build_envelope(operation: str, params: dict[str, Any]) -> str:
    ns = settings.SOAP_NAMESPACE
    body_inner = "".join(
        f"<{k}>{escape(str(v))}</{k}>" for k, v in params.items() if v is not None
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
        "<soap:Body>"
        f'<{operation} xmlns="{ns}">{body_inner}</{operation}>'
        "</soap:Body>"
        "</soap:Envelope>"
    )


def _parse_fault(xml_text: str) -> Optional[SoapError]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    fault_el = None
    for el in root.iter():
        if _strip_ns(el.tag) == "Fault":
            fault_el = el
            break
    if fault_el is None:
        return None
    code = _find_text(fault_el, "faultcode") or "SOAP_FAULT"
    msg = _find_text(fault_el, "faultstring") or xml_text[:300]
    # Normalize known sandbox fault codes
    combined = f"{code} {msg}".upper()
    if "SESSION_EXPIRED" in combined or "SESSION EXPIRED" in combined or "INVALID SESSION" in combined:
        return SoapError("SESSION_EXPIRED", msg)
    if "SYSTEM_BUSY" in combined or "BUSY" in combined or "RETRY LATER" in combined:
        return SoapError("SYSTEM_BUSY", msg)
    if "POLICY_NOT_FOUND" in combined or "NOT FOUND" in combined:
        return SoapError("POLICY_NOT_FOUND", msg)
    if "INVALID_REQUEST" in combined:
        return SoapError("INVALID_REQUEST", msg)
    return SoapError(code, msg)


class StarrSoapClient:
    """Async SOAP 1.1 client with session pooling, auto-relogin, retries, and idempotency."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._token: Optional[str] = None
        self._token_created_at: float = 0.0
        self._calls_on_token: int = 0
        self._total_logins: int = 0
        self._total_calls: int = 0
        self._total_retries: int = 0
        self._last_error: Optional[str] = None

    def session_info(self) -> dict[str, Any]:
        age = round(time.time() - self._token_created_at, 1) if self._token else None
        return {
            "endpoint": settings.SOAP_ENDPOINT,
            "has_active_token": bool(self._token),
            "token_age_seconds": age,
            "calls_on_token": self._calls_on_token,
            "max_age_seconds": settings.SOAP_SESSION_MAX_AGE_SECONDS,
            "max_calls": settings.SOAP_SESSION_MAX_CALLS,
            "total_logins": self._total_logins,
            "total_calls": self._total_calls,
            "total_retries": self._total_retries,
            "last_error": self._last_error,
        }

    def _is_token_stale(self) -> bool:
        if not self._token:
            return True
        if time.time() - self._token_created_at >= settings.SOAP_SESSION_MAX_AGE_SECONDS:
            return True
        if self._calls_on_token >= settings.SOAP_SESSION_MAX_CALLS:
            return True
        return False

    async def _post_soap(self, operation: str, params: dict[str, Any]) -> ET.Element:
        envelope = _build_envelope(operation, params)
        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{settings.SOAP_NAMESPACE}/{operation}"',
        }
        async with httpx.AsyncClient(timeout=settings.SOAP_TIMEOUT_SECONDS) as client:
            resp = await client.post(settings.SOAP_ENDPOINT, content=envelope.encode("utf-8"), headers=headers)
        fault = _parse_fault(resp.text)
        if fault is not None:
            raise fault
        if resp.status_code >= 500:
            raise SoapError("SYSTEM_BUSY", f"HTTP {resp.status_code}: {resp.text[:200]}")
        if resp.status_code >= 400:
            raise SoapError("INVALID_REQUEST", f"HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return ET.fromstring(resp.text)
        except ET.ParseError as exc:
            raise SoapError("PARSE_ERROR", f"Invalid XML from core: {exc}") from exc

    async def _ensure_session(self, force: bool = False) -> str:
        async with self._lock:
            if not force and not self._is_token_stale() and self._token:
                return self._token
            for attempt in range(1, settings.SOAP_MAX_RETRIES + 2):
                try:
                    root = await self._post_soap(
                        "Login",
                        {"Username": settings.SOAP_USERNAME, "Password": settings.SOAP_PASSWORD},
                    )
                    token = _find_text(root, "SessionToken")
                    if not token:
                        raise SoapError("LOGIN_FAILED", "No SessionToken in Login response")
                    self._token = token
                    self._token_created_at = time.time()
                    self._calls_on_token = 0
                    self._total_logins += 1
                    self._last_error = None
                    log_audit(None, "soap_client", "soap_login", {"attempt": attempt, "total_logins": self._total_logins})
                    return token
                except SoapError as exc:
                    self._last_error = str(exc)
                    if exc.code == "SYSTEM_BUSY" and attempt <= settings.SOAP_MAX_RETRIES:
                        self._total_retries += 1
                        await asyncio.sleep((0.6 * (2 ** (attempt - 1))) + random.uniform(0.05, 0.25))
                        continue
                    raise
                except httpx.HTTPError as exc:
                    self._last_error = str(exc)
                    if attempt <= settings.SOAP_MAX_RETRIES:
                        self._total_retries += 1
                        await asyncio.sleep((0.6 * (2 ** (attempt - 1))) + random.uniform(0.05, 0.25))
                        continue
                    raise SoapError("NETWORK_ERROR", str(exc)) from exc
        raise SoapError("LOGIN_FAILED", "Exhausted login retries")

    async def _call_with_session(
        self, operation: str, params_without_token: dict[str, Any], claim_id: Optional[str] = None
    ) -> ET.Element:
        relogged_in = False
        for attempt in range(1, settings.SOAP_MAX_RETRIES + 2):
            token = await self._ensure_session(force=False)
            params = {"SessionToken": token, **params_without_token}
            try:
                root = await self._post_soap(operation, params)
                self._calls_on_token += 1
                self._total_calls += 1
                self._last_error = None
                return root
            except SoapError as exc:
                self._last_error = str(exc)
                if exc.code == "SESSION_EXPIRED" and not relogged_in:
                    relogged_in = True
                    log_audit(claim_id, "soap_client", "soap_session_expired_retry", {"operation": operation})
                    await self._ensure_session(force=True)
                    continue
                if exc.code == "SYSTEM_BUSY" and attempt <= settings.SOAP_MAX_RETRIES:
                    self._total_retries += 1
                    await asyncio.sleep((0.7 * (2 ** (attempt - 1))) + random.uniform(0.1, 0.3))
                    continue
                raise
            except httpx.HTTPError as exc:
                self._last_error = str(exc)
                if attempt <= settings.SOAP_MAX_RETRIES:
                    self._total_retries += 1
                    await asyncio.sleep((0.7 * (2 ** (attempt - 1))) + random.uniform(0.1, 0.3))
                    continue
                raise SoapError("NETWORK_ERROR", str(exc)) from exc
        raise SoapError("SYSTEM_BUSY", f"Exhausted retries for {operation}")

    async def get_policy(self, policy_number: str, claim_id: Optional[str] = None) -> PolicyInfo:
        t0 = time.time()
        root = await self._call_with_session("GetPolicy", {"PolicyNumber": policy_number}, claim_id=claim_id)
        ms = int((time.time() - t0) * 1000)
        info = PolicyInfo(
            policy_number=_find_text(root, "PolicyNumber") or policy_number,
            plan=_find_text(root, "Plan"),
            member_name=_find_text(root, "MemberName"),
            age=int(float(_find_text(root, "Age") or 0)),
            gender=_find_text(root, "Gender"),
            date_of_birth=_find_text(root, "DateOfBirth"),
            sum_insured=float(_find_text(root, "SumInsured") or 0),
            first_policy_start_date=_find_text(root, "FirstPolicyStartDate"),
        )
        log_audit(
            claim_id,
            "soap_client",
            "soap_get_policy",
            {"policy_number": policy_number, "plan": info.plan, "sum_insured": info.sum_insured, "latency_ms": ms},
        )
        return info

    @staticmethod
    def make_request_id(claim_id: str, decision: str, payable_amount: float) -> str:
        raw = f"{claim_id}:{decision.upper()}:{round(float(payable_amount))}"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        return f"REQ-{claim_id}-{digest}"

    async def submit_claim_decision(
        self,
        claim_id: str,
        decision: str,
        payable_amount: float,
        remarks: str,
        request_id: Optional[str] = None,
    ) -> dict[str, Any]:
        req_id = request_id or self.make_request_id(claim_id, decision, payable_amount)
        existing = get_soap_submission(req_id)
        if existing:
            log_audit(
                claim_id,
                "soap_client",
                "soap_submit_idempotent_hit",
                {"request_id": req_id, "reference_number": existing["reference_number"]},
            )
            return {
                "request_id": req_id,
                "reference_number": existing["reference_number"],
                "status": existing["status"],
                "idempotent_replay": True,
            }

        t0 = time.time()
        root = await self._call_with_session(
            "SubmitClaimDecision",
            {
                "ClaimId": claim_id,
                "Decision": decision.upper(),
                "PayableAmount": int(round(float(payable_amount))),
                "Remarks": remarks[:400],
                "RequestId": req_id,
            },
            claim_id=claim_id,
        )
        ms = int((time.time() - t0) * 1000)
        ref = _find_text(root, "ReferenceNumber")
        status = _find_text(root, "Status")
        payload = {"reference_number": ref, "status": status, "latency_ms": ms}
        save_soap_submission(req_id, claim_id, decision.upper(), payable_amount, remarks, ref, status, payload)
        log_audit(
            claim_id,
            "soap_client",
            "soap_submit_decision",
            {"request_id": req_id, "decision": decision.upper(), "payable_amount": payable_amount, **payload},
        )
        return {"request_id": req_id, **payload, "idempotent_replay": False}

    async def get_claim_status(self, claim_id: str) -> dict[str, Any]:
        root = await self._call_with_session("GetClaimStatus", {"ClaimId": claim_id}, claim_id=claim_id)
        status = _find_text(root, "Status")
        ref = _find_text(root, "ReferenceNumber")
        amt = _find_text(root, "PayableAmount")
        data = {
            "claim_id": claim_id,
            "status": status,
            "reference_number": ref,
            "payable_amount": float(amt) if amt else None,
        }
        log_audit(claim_id, "soap_client", "soap_reconcile_status", data)
        return data


soap_client = StarrSoapClient()
