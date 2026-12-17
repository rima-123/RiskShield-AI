# Architecture

**Single deployable.** FastAPI serves the REST API under `/api` and, when `frontend/dist` exists, the built React app with an SPA fallback. SQLite (WAL mode) stores everything.

## Backend modules (`backend/app`)
| Module | Role |
|---|---|
| `config.py` | Env-based settings (no secrets in code) |
| `db.py` | SQLAlchemy models: Customer, Transaction, Alert, CaseNote, AuditLog, AgentRun |
| `features.py` | Per-customer `Profile` (running stats, seen cities/countries/beneficiaries, hour histogram) and feature vector |
| `scoring.py` | Signal detection, weighing, combining, counterfactuals, Isolation Forest wrapper |
| `agents.py` | `DetectionAgent`, `RiskAssessmentAgent`, `ExplanationAgent`, `ResponseAgent`, `Orchestrator` |
| `services.py` | Analyse-and-store, seeding, CSV ingestion, alert/case operations, audit |
| `analytics.py` | Dashboard, risk intelligence and impact metrics computed from the DB |
| `copilot.py` | Intent router answering from live data; optional LLM wrap |
| `llm.py` | Optional Gemini/OpenAI adapter (falls back to local on any failure) |
| `reports.py` | CSV and PDF generation (reportlab), formula-injection neutralisation |
| `simulator.py` | Scenario definitions, runner, what-if scorer |
| `synthetic.py` | Seeded synthetic data generator |
| `routes.py`, `main.py`, `schemas.py` | HTTP layer, validation, CORS, security headers, error handlers |

## Agent pipeline
1. **Detection**: builds features from earlier history, runs the anomaly model, detects signals.
2. **Risk Assessment**: weighs signals into points, combines with the ML component, assigns the level.
3. **Explanation**: writes the grounded explanation, evidence and counterfactuals (local engine; optional LLM may rephrase and is labelled).
4. **Response**: chooses an action, decides if an alert and human approval are needed.

Each step is timed and the trace stored in `agent_runs`. Only `decide_alert` (a human approve/reject) can resolve an alert.

## Frontend (`frontend/src`)
Vite + React 18 + TypeScript + Tailwind (CSS-variable theme for light/dark), Recharts, Framer Motion, Lucide. A global `AppContext` holds theme, analyst name, a `dataVersion` counter (bumped after any mutation so views refetch) and the transaction drawer. Pages are lazily loaded.

## Security notes
Pydantic validation on every input; SQLAlchemy parameterised queries; configurable CORS; security headers; CSV export neutralises leading `= + - @`; upload size and row validation; audit log for every state change; no credentials in the repo.
