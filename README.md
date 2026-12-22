<div align="center">
  <img src="frontend/public/favicon.svg" alt="Starr Health Logo" width="76" height="76" />
  <h1>Starr Health Claims Copilot</h1>
  <p><strong>Rules-first, explainable health insurance claims adjudication — from scanned PDFs to legacy SOAP core.</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/FastAPI-async-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/React-19%20%2B%20TypeScript-0D9488?style=flat-square&logo=react&logoColor=white" alt="React" />
    <img src="https://img.shields.io/badge/Tailwind-v4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS" />
    <img src="https://img.shields.io/badge/Vision%20OCR-Gemini%203.5%20Flash%20Lite-4285F4?style=flat-square&logo=google&logoColor=white" alt="Gemini" />
    <img src="https://img.shields.io/badge/Docker-ready-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker" />
    <img src="https://img.shields.io/badge/Dev%20Cost-%E2%82%B90-10B981?style=flat-square" alt="Zero cost" />
  </p>
</div>

---

## Screenshots

### Operations Home (Dark Mode, Live Queue Snapshot)
<p align="center">
  <img src="docs/assets/home.jpg" alt="Starr Health Claims Copilot Homepage" width="900" />
</p>

### Claim Workbench (Source-Linked Fields & Deterministic Adjudication)
<p align="center">
  <img src="docs/assets/workbench.jpg" alt="Starr Health Claim Workbench" width="900" />
</p>

> Features **Light & Dark theme** toggle, smooth animations, **drag-and-drop multi-file upload**, live **5-step processing tracker**, click-to-jump source page viewer, mandatory override audit trail, and **grounded per-claim Officer Chat**.

---

## Architecture

```mermaid
flowchart LR
    A["PDF / JPG Upload<br/>or POST /api/eval/claims"] --> B["Async SQLite Queue<br/>(retries + progress)"]
    B --> C["PyMuPDF + Pillow<br/>(render, sha256, dhash)"]
    B --> D["SOAP Core Adapter<br/>(session pool, retry, RequestId)"]
    C --> E["Gemini Vision VLM<br/>(Hindi/English Rx + disk cache)"]
    E --> F["Fraud & Quality Gate<br/>(Clause 7.4 — pure Python)"]
    D --> F
    F --> G["Deterministic Rules Engine<br/>(policies.json — zero LLM math)"]
    G --> H["Officer Workbench UI<br/>(override + Claim Chat)"]
    G --> I["Append-Only Audit Log<br/>& Reproducible Evals"]
```

### Why We Keep Money Math Out of the LLM
| Step | Owner | Why |
|---|---|---|
| Payable rupee math (non-payables, proportionate deduction, sub-limit, co-pay, SI cap) | **Deterministic Python + `policies.json`** | 100% reproducible, zero hallucinated arithmetic, instant auditability & trivial M7 policy updates |
| Fraud checks (`duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`) | **Pure Python + `sha256` / `dhash`** | Exact cross-claim duplicate matching and arithmetic checks |
| OCR, handwritten English/Hindi Rx extraction, grounded Officer Chat | **Gemini Vision (cached by `sha256`)** | Excels at noisy scans, phone photos, and handwriting |

---

## Policy Rules Matrix (`backend/app/policies.json`)

| Plan | Room Limit (4.1) | ICU Limit (4.1) | Cataract Sub-limit (4.3) | Co-pay (6.1) | Waiting Periods (3.1 / 3.2) |
|---|---|---|---|---|---|
| **Starr Smart Health** | 1% of SI / day | 2% of SI / day | ₹40,000 / eye | 10% if age ≥ 61 | 30 days / 24 months |
| **Starr Family Floater** | ₹6,000 / day | ₹12,000 / day | ₹35,000 / eye | None (0%) | 30 days / 24 months |
| **Starr Senior Care** | ₹5,000 / day | ₹10,000 / day | ₹30,000 / eye | 20% all claims | 30 days / 24 months |

---

## Verified Results

| Metric (`evals/latest_eval.json`, `CLM001`–`CLM004` live SOAP + cached VLM) | Score |
|---|---|
| **Decision accuracy** | **100%** (4/4 — `approve`, `partial`, proportionate deduction) |
| **Payable MAE** | **₹0.00** (exact rupee match on every claim) |
| **Macro field F1** | **1.00** (`patient_name`, `admission_date`, `discharge_date`, `diagnosis`, `total_billed`) |
| **Est. production cost / claim** | **₹0.69** (Gemini Flash reference pricing) · **₹0.00 dev cost** |
| **Unit tests (`pytest -v`)** | **5 / 5 passing** |

---

## Automated Grader Hook

Enabled via `ENABLE_EVAL_HOOK=true`:

- **`POST /api/eval/claims`** — `{"claim_id", "policy_number", "files": ["<url>", ...], "network": true}` → returns `{"status_url"}`
- **`GET /api/eval/claims/{claim_id}`** — returns:
  ```json
  {
    "status": "queued | processing | ready | failed",
    "result": {
      "decision": "approve | partial | reject | query",
      "payable_amount": 51300,
      "fields": {
        "patient_name": "Geeta Menon",
        "admission_date": "2026-11-21",
        "discharge_date": "2026-11-27",
        "diagnosis": "Dengue fever",
        "total_billed": 51950
      },
      "fraud_flags": []
    }
  }
  ```

---

## Quick Start

### 1. Local Development (₹0)
```bash
cp .env.example .env
# Add your free GEMINI_API_KEY from https://aistudio.google.com/apikey

# Backend (FastAPI)
uv venv .venv && source .venv/bin/activate
uv pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000

# Frontend (React + Vite + Tailwind)
cd frontend && npm install && npm run dev
```

### 2. Docker / On-Prem (Bonus + Single Container)
```bash
docker compose up --build
```
Serves both the React Officer Workbench and FastAPI backend on one port (`8000`).

### 3. Tests & Reproducible Evals
```bash
pytest -v                     # Deterministic rules + fraud tests (zero API cost)
python evals/run_eval.py 20   # Gold-set eval -> evals/latest_eval.json
```

---

## Documentation

- **[Discovery, Architecture, Rollout & India Data Residency (M1)](docs/DISCOVERY_ARCHITECTURE.md)**
- **[Changelog (M7 Change Request Tracking)](CHANGELOG.md)**
- **Interactive API Docs:** `/docs` on any running instance
