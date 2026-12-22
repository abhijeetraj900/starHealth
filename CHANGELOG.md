# Changelog

All notable changes (including mid-week Change Requests under **M7**) are recorded here with updated eval results.

## [1.0.0] - 2026-12-21
### Added
- Async ingestion pipeline (`PyMuPDF` + `Pillow` + `Gemini 2.5 Flash` with `sha256` disk caching, retries, and persistent SQLite queue).
- Deterministic rules engine driven by `backend/app/policies.json` (clauses 1.3, 3.1, 3.2, 4.1, 4.2, 4.3, 5.1, 6.1, 7.4).
- Fraud & document quality detector (`duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`).
- SOAP 1.1 core adapter with session pooling, auto re-login on `SESSION_EXPIRED`, exponential backoff on `SYSTEM_BUSY`, and idempotent `RequestId`.
- Exact automated grader hook: `POST /api/eval/claims` and `GET /api/eval/claims/{claim_id}` gated by `ENABLE_EVAL_HOOK`.
- React + TypeScript + Vite + Tailwind Officer Workbench (queue, split-pane source-linked claim view, override logging, grounded claim chat, audit trail, evals dashboard).
- `Dockerfile` and `docker-compose.yml` for zero-cost / on-prem deployment.
- Unit tests (`tests/test_rules_and_fraud.py`) and reproducible eval harness (`evals/run_eval.py`).
