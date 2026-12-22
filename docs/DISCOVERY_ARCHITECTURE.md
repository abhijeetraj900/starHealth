# Discovery, Architecture & Rollout Plan (M1)

**Client:** Starr Health Insurance (40,000 claims/month, 10–40 pages/claim)  
**Target:** Reduce turnaround from **4 days** to **< 4 hours** for straight-through/assisted claims while keeping PHI inside India and preserving full officer control over edge cases.

---

## 1. Architecture Overview

```text
[Multi-file PDF / JPG Upload]  or  [POST /api/eval/claims]
                │
                ▼
     Async Queue (SQLite + asyncio worker, retries & progress)
                │
       ┌────────┴────────┐
       ▼                 ▼
 PyMuPDF + Pillow   SOAP Core Adapter (httpx + XML)
 (render, sha256,   (session pool, auto re-login on
  perceptual dhash)  SESSION_EXPIRED, backoff, RequestId)
       │                 │
       ▼                 │
 Gemini 2.5 Flash VLM    │
 (page class + JSON +    │
  Hindi/English Rx;      │
  disk cached by sha256) │
       │                 │
       └────────┬────────┘
                ▼
  Fraud & Quality Signals (Clause 7.4 — pure Python)
  duplicate_bill · impossible_dates · total_mismatch · name_age_mismatch
                │
                ▼
  Deterministic Adjudication Rules Engine (`policies.json`)
  Waiting periods (3.1/3.2) → Non-payables (5.1) →
  Room rent proportionate (4.1/4.2) → Cataract sub-limit (4.3) →
  Co-pay (6.1) → Sum insured cap (1.3)
                │
                ▼
  Officer Workbench (React + Vite) + Grounded Claim Chat
  Source-linked fields · line-by-line reasons · mandatory override reason
                │
                ▼
  Append-Only Audit Log (`audit_logs`) & Reproducible Evals (`evals/`)
```

---

## 2. What Is Kept Out of the LLM (and Why)

| Decision / Step | Owner | Why kept out of the LLM |
|---|---|---|
| Payable rupee math (non-payables, proportionate deduction, sub-limit, co-pay, SI cap) | Deterministic Python + `policies.json` | 100% reproducible, zero hallucinated arithmetic, instant auditability & easy mid-week change requests (M7) |
| Fraud checks (`duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`) | Pure Python + `sha256` / `dhash` | Exact cross-claim matching and date/sum arithmetic with zero false negatives from prompt drift |
| Final `approve / partial / reject / query` gate | Deterministic rules + human override | Regulator expects explainable, policy-cited decisions and human sign-off on flagged claims |
| OCR, handwritten English/Hindi Rx reading, unstructured extraction, grounded chat | Vision LLM (Gemini 2.5 Flash) | Excels at noisy scans, phone photos, and handwriting |

---

## 3. 5-Officer Pilot Rollout Plan (4 Weeks)

- **Week 1 (Shadow Mode):** 5 senior claims officers process normal queue in parallel with copilot; zero auto-sync to core SOAP. Measure agreement rate, payable MAE, and false fraud alerts.
- **Week 2 (Assisted Mode):** Officers use the workbench as primary reader; copilot pre-fills extracted fields + line-item table; human clicks Save & Push to SOAP for every claim.
- **Week 3 (Calibrate & Change Request):** Tune thresholds from override reasons; deploy policy updates via `policies.json` with before/after eval comparison.
- **Week 4 (Scale Gate):** Expand to 25+ officers once:
  - Decision agreement ≥ 92% on clean claims
  - Payable MAE ≤ ₹250
  - Fraud recall = 100% on planted cases, false positive rate < 5%
  - Officer override rate trending down week-over-week

---

## 4. Success Metrics

- **Turnaround time:** 4 days → < 4 hours (median) / < 30s copilot prep per claim
- **Extraction accuracy:** Field-level F1 ≥ 0.95 (name, dates, diagnosis, total billed)
- **Adjudication accuracy:** Payable MAE and exact-match rate on gold set
- **Cost per claim:** Tracked via token usage in `evals/latest_eval.json`
- **Audit completeness:** 100% of automated steps, SOAP calls, and human overrides logged

---

## 5. Key Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Legacy SOAP core slowness (2–6s) & expiring sessions | Single pooled session with proactive refresh (4 min / 20 calls), auto-relogin on `SESSION_EXPIRED`, exponential backoff on `SYSTEM_BUSY`, idempotent `RequestId` |
| Tampered / duplicate bills across claims | Persist `sha256`, perceptual `dhash`, and `bill_number` fingerprints; route all hits to `query` |
| LLM rate limits / outages | Disk cache keyed by `sha256`, bounded retry with backoff, async persistent queue |
| Mid-week policy scope changes (M7) | Declarative `backend/app/policies.json` decoupled from prompts & UI |
| Regulatory / officer trust | Every extracted field links to its source page image; every rupee deduction cites a clause; mandatory override reason |

---

## 6. India Data Residency Approach

- **Demo / Dev Environment (₹0):** Runs strictly on **synthetic** dataset claims using free-tier Gemini AI Studio and local SQLite.
- **Production (Insurer Environment):**
  - Deploy inside **AWS `ap-south-1` (Mumbai)** / **GCP `asia-south1` (Mumbai)** or **on-premises** using the included `docker-compose.yml`.
  - Swap SQLite → managed **PostgreSQL in Mumbai** and local disk → **S3 `ap-south-1` / MinIO** with KMS encryption at rest and TLS 1.3 in transit.
  - Route vision/LLM inference strictly to **in-region endpoints** (e.g., Vertex AI `asia-south1` with zero-data-retention) or **self-hosted open-weights VLM** (`Qwen2.5-VL` / `PaddleOCR`) inside the insurer VPC so zero PHI leaves India.
