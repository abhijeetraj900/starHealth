from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import time
from pathlib import Path
from typing import Any, Optional

import pymupdf
from PIL import Image

from .config import settings
from .models import ExtractedPage, LineItem, PageType

# Gemini 2.5 Flash reference pricing in INR (for G1 cost-per-claim eval estimate; ₹84/USD)
# Free-tier actual cost during development is ₹0.
_PRICE_IN_INR_PER_1M = 0.30 * 84.0
_PRICE_OUT_INR_PER_1M = 2.50 * 84.0

EXTRACTION_PROMPT = """You are an expert Indian health insurance claims document extractor.
Analyze this single claim document page (it may be a scanned hospital bill, discharge summary, handwritten English or Hindi prescription, lab report, or Starr Health member ID card).

Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):
{
  "page_type": "bill" | "discharge" | "prescription" | "lab" | "id" | "other",
  "confidence": 0.0 to 1.0,
  "language": "en" | "hi" | "mixed",
  "is_handwritten": true | false,
  "patient_name": string or null,
  "age": integer or null,
  "dob": "YYYY-MM-DD" or null,
  "sex": "M" | "F" | null,
  "policy_number": string or null,
  "admission_date": "YYYY-MM-DD" or null,
  "discharge_date": "YYYY-MM-DD" or null,
  "bill_date": "YYYY-MM-DD" or null,
  "bill_number": string or null,
  "hospital_name": string or null,
  "diagnosis": string or null,
  "procedure": string or null,
  "is_accident": true | false,
  "is_icu": true | false,
  "room_type": string or null,
  "room_rate_per_day": number or null,
  "room_days": integer or null,
  "declared_total": number or null,
  "line_items": [
    {
      "description": string,
      "amount": number,
      "category": "room_rent" | "nursing" | "doctor" | "surgeon" | "anaesthetist" | "ot" | "pharmacy" | "implants" | "consumables" | "diagnostics" | "non_payable" | "other"
    }
  ],
  "raw_text": "concise plain-text transcription of key text on the page (translate Hindi prescriptions to English alongside original if present)"
}

Rules:
- Copy numbers EXACTLY as printed on the bill (do NOT fix arithmetic mismatches — report declared_total exactly as shown AND every line_item exactly as shown).
- Copy dates EXACTLY as printed on the document (even if discharge_date < admission_date — do NOT correct them).
- For diagnosis, omit ICD codes in parentheses (e.g. "Dengue fever" instead of "Dengue fever (A90)").
- Normalize policy numbers without spaces.
- If a field is not visible on this page, return null.
"""


def compute_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def compute_dhash(image: Image.Image, hash_size: int = 8) -> str:
    resized = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(resized.getdata())
    bits = []
    for row in range(hash_size):
        offset = row * (hash_size + 1)
        for col in range(hash_size):
            bits.append(1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
    val = 0
    for b in bits:
        val = (val << 1) | b
    return f"{val:0{hash_size * hash_size // 4}x}"


def render_file_to_images(file_path: Path, max_dim: int = 1600) -> list[tuple[bytes, Image.Image, str]]:
    """Render PDF pages or load image into JPEG bytes + PIL image + dhash."""
    ext = file_path.suffix.lower()
    out: list[tuple[bytes, Image.Image, str]] = []
    if ext == ".pdf":
        doc = pymupdf.open(str(file_path))
        try:
            for page in doc:
                pix = page.get_pixmap(dpi=160, colorspace=pymupdf.csRGB)
                img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                if max(img.size) > max_dim:
                    img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=88)
                out.append((buf.getvalue(), img, compute_dhash(img)))
        finally:
            doc.close()
    else:
        img = Image.open(str(file_path)).convert("RGB")
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        out.append((buf.getvalue(), img, compute_dhash(img)))
    return out


def save_rendered_preview(claim_id: str, file_name: str, page_index: int, jpeg_bytes: bytes) -> Path:
    dest_dir = settings.CACHE_DIR / "renders" / claim_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file_name)
    out_path = dest_dir / f"{safe_name}_p{page_index}.jpg"
    out_path.write_bytes(jpeg_bytes)
    return out_path


def _clean_json_text(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def _estimate_cost_inr(tokens_in: int, tokens_out: int) -> float:
    return (tokens_in / 1_000_000.0) * _PRICE_IN_INR_PER_1M + (tokens_out / 1_000_000.0) * _PRICE_OUT_INR_PER_1M


def estimate_cost_inr(tokens_in: int, tokens_out: int) -> float:
    return _estimate_cost_inr(tokens_in, tokens_out)


def _cache_path(sha: str, page_index: int) -> Path:
    return settings.CACHE_DIR / "extractions" / f"{sha}_p{page_index}.json"


async def _extract_page_gemini(jpeg_bytes: bytes) -> tuple[dict[str, Any], int, int]:
    from google import genai
    from google.genai import types

    if not settings.GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Create a free key at https://aistudio.google.com/apikey and add it to .env"
        )

    fallback_models = []
    for m in (settings.GEMINI_MODEL, "gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"):
        if m and m not in fallback_models:
            fallback_models.append(m)

    def _call(model_name: str) -> tuple[dict[str, Any], int, int]:
        client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(
                timeout=20000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resp = client.models.generate_content(
            model=model_name,
            contents=[
                types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"),
                EXTRACTION_PROMPT,
            ],
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
            ),
        )
        raw = _clean_json_text(resp.text or "{}")
        data = json.loads(raw)
        usage = getattr(resp, "usage_metadata", None)
        tin = int(getattr(usage, "prompt_token_count", 0) or 0)
        tout = int(getattr(usage, "candidates_token_count", 0) or 0)
        return data, tin, tout

    last_err: Optional[Exception] = None
    for model_name in fallback_models:
        t0 = time.time()
        try:
            res = await asyncio.wait_for(asyncio.to_thread(_call, model_name), timeout=25.0)
            print(f"[extractor] {model_name} OK in {time.time() - t0:.2f}s", flush=True)
            return res
        except asyncio.TimeoutError as exc:
            print(f"[extractor] {model_name} TIMEOUT after {time.time() - t0:.2f}s", flush=True)
            last_err = exc
            continue
        except Exception as exc:
            msg = str(exc).lower()
            print(f"[extractor] {model_name} ERR in {time.time() - t0:.2f}s: {str(exc)[:140]}", flush=True)
            last_err = exc
            if any(k in msg for k in ("404", "not_found", "429", "quota", "resource_exhausted", "503", "504", "unavailable", "deadline")):
                continue
            raise
    raise RuntimeError(f"Gemini extraction failed across {fallback_models}: {last_err}")


async def extract_file_pages(claim_id: str, file_path: Path) -> list[ExtractedPage]:
    file_bytes = file_path.read_bytes()
    sha = compute_sha256(file_bytes)
    rendered = await asyncio.to_thread(render_file_to_images, file_path)
    pages: list[ExtractedPage] = []

    for idx, (jpeg_bytes, _img, dhash) in enumerate(rendered):
        await asyncio.to_thread(save_rendered_preview, claim_id, file_path.name, idx, jpeg_bytes)
        cpath = _cache_path(sha, idx)
        tin = 0
        tout = 0
        data: dict[str, Any]

        if cpath.exists():
            data = json.loads(cpath.read_text(encoding="utf-8"))
        elif settings.EXTRACTOR_PROVIDER == "mock" or not settings.GEMINI_API_KEY:
            # Offline fallback so local UI & tests work before a Gemini key is added
            data = _mock_extract_fallback(file_path.name)
        else:
            data, tin, tout = await _extract_page_gemini(jpeg_bytes)
            cpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

        raw_type = str(data.get("page_type") or "other").lower()
        page_type: PageType = (
            raw_type if raw_type in {"bill", "discharge", "prescription", "lab", "id", "other"} else "other"
        )
        items: list[LineItem] = []
        for li in data.get("line_items") or []:
            try:
                items.append(
                    LineItem(
                        description=str(li.get("description", "")).strip(),
                        amount=float(li.get("amount", 0)),
                        category=str(li.get("category", "other")).lower(),
                        page_index=idx,
                        file_name=file_path.name,
                    )
                )
            except (TypeError, ValueError):
                continue

        age_val = data.get("age")
        try:
            age_int = int(age_val) if age_val is not None else None
        except (TypeError, ValueError):
            age_int = None

        room_days_val = data.get("room_days")
        try:
            room_days_int = int(room_days_val) if room_days_val is not None else None
        except (TypeError, ValueError):
            room_days_int = None

        pages.append(
            ExtractedPage(
                file_name=file_path.name,
                page_index=idx,
                page_type=page_type,
                confidence=float(data.get("confidence") or 0.9),
                sha256=sha,
                dhash=dhash,
                patient_name=data.get("patient_name"),
                age=age_int,
                dob=data.get("dob"),
                sex=data.get("sex"),
                policy_number=data.get("policy_number"),
                admission_date=data.get("admission_date"),
                discharge_date=data.get("discharge_date"),
                bill_date=data.get("bill_date"),
                bill_number=data.get("bill_number"),
                hospital_name=data.get("hospital_name"),
                diagnosis=data.get("diagnosis"),
                procedure=data.get("procedure"),
                is_accident=bool(data.get("is_accident", False)),
                is_icu=bool(data.get("is_icu", False)),
                room_type=data.get("room_type"),
                room_rate_per_day=float(data["room_rate_per_day"]) if data.get("room_rate_per_day") is not None else None,
                room_days=room_days_int,
                declared_total=float(data["declared_total"]) if data.get("declared_total") is not None else None,
                line_items=items,
                raw_text=str(data.get("raw_text") or ""),
                language=str(data.get("language") or "en"),
                is_handwritten=bool(data.get("is_handwritten", False)),
                tokens_in=tin,
                tokens_out=tout,
            )
        )
    return pages


def _mock_extract_fallback(file_name: str) -> dict[str, Any]:
    return {
        "page_type": "other",
        "confidence": 0.0,
        "language": "en",
        "is_handwritten": False,
        "raw_text": f"[Offline mode: add GEMINI_API_KEY in .env to extract {file_name}]",
        "line_items": [],
    }


async def answer_claim_question(claim: dict[str, Any], question: str) -> dict[str, Any]:
    """Bonus: grounded officer chat scoped strictly to one claim's documents and policy."""
    context = {
        "claim_id": claim.get("claim_id"),
        "policy": claim.get("policy"),
        "result": claim.get("result"),
        "pages": [
            {
                "file_name": p.get("file_name"),
                "page_type": p.get("page_type"),
                "raw_text": p.get("raw_text", "")[:1500],
                "declared_total": p.get("declared_total"),
                "admission_date": p.get("admission_date"),
                "discharge_date": p.get("discharge_date"),
                "diagnosis": p.get("diagnosis"),
                "bill_number": p.get("bill_number"),
            }
            for p in (claim.get("pages") or [])
        ],
    }

    if not settings.GEMINI_API_KEY:
        res = claim.get("result") or {}
        return {
            "answer": (
                f"(Offline grounded summary) Decision is **{res.get('decision', 'N/A')}** with payable "
                f"**₹{res.get('payable_amount', 0):,}** out of **₹{res.get('total_billed', 0):,}**. "
                f"Reason: {res.get('reason', 'N/A')}. Add `GEMINI_API_KEY` in `.env` for free-form chat."
            ),
            "citations": res.get("policy_clauses", []),
        }

    from google import genai
    from google.genai import types

    prompt = (
        "You are a concise claims copilot assistant for Starr Health Insurance. "
        "Answer the officer's question ONLY using the claim context below. "
        "Always cite exact file names (e.g. scan_01.pdf) and policy clause numbers (e.g. clause 4.2, 5.1, 6.1, 7.4). "
        "If the context does not contain the answer, say so clearly.\n\n"
        f"CLAIM CONTEXT:\n{json.dumps(context, ensure_ascii=False, default=str)[:14000]}\n\n"
        f"OFFICER QUESTION: {question}"
    )

    def _call() -> str:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        resp = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1),
        )
        return resp.text or "No answer generated."

    answer = await asyncio.to_thread(_call)
    res = claim.get("result") or {}
    return {"answer": answer.strip(), "citations": res.get("policy_clauses", [])}
