# Starr Health Claims Copilot

An end-to-end, **₹0 dev-cost** health insurance claims copilot: async document ingestion, deterministic rules adjudication with policy clause citations, fraud/quality detection, legacy SOAP core adapter, append-only audit trail, reproducible evals, and an Officer Workbench UI.

## Quick Start (Local, ₹0)

1. **Get a free Gemini API key** (no credit card required) at [Google AI Studio](https://aistudio.google.com/apikey) and configure `.env`:
   ```bash
   cp .env.example .env
   # Set GEMINI_API_KEY=...
   ```
2. **Backend (FastAPI)**:
   ```bash
   uv venv .venv && source .venv/bin/activate
   uv pip install -r backend/requirements.txt
   uvicorn app.main:app --app-dir backend --reload --port 8000
   ```
3. **Frontend (React + Vite + Tailwind)**:
   ```bash
   cd frontend && npm install && npm run dev
   ```
   Open `http://localhost:5173`. (In production Docker, FastAPI serves the built SPA directly on one port!)

## Automated Grader Eval Hook

Enabled with `ENABLE_EVAL_HOOK=true`:
- `POST /api/eval/claims` — accepts `{"claim_id", "policy_number", "files": ["<url>", ...], "network": true}`, returns `{"status_url"}`.
- `GET /api/eval/claims/{claim_id}` — returns `{"status": "queued|processing|ready|failed", "result": {"decision", "payable_amount", "fields": {...}, "fraud_flags": [...]}}`.

## Tests & Reproducible Evals

```bash
# Deterministic rules + fraud tests (zero API cost)
pytest -v

# Gold-set evaluation (saves evals/latest_eval.json)
python evals/run_eval.py 20
```

## On-Prem / Single-Container Deploy (Bonus + ₹0 Hosting)

```bash
docker compose up --build
```
The `Dockerfile` also deploys cleanly on **Hugging Face Spaces (Docker)** for a free, always-available public HTTPS endpoint.

See [docs/DISCOVERY_ARCHITECTURE.md](docs/DISCOVERY_ARCHITECTURE.md) for the M1 rollout plan, risk register, and India data residency architecture, and [CHANGELOG.md](CHANGELOG.md) for change request tracking.
