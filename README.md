<div align="center">

# 🛡️ RiskShield AI

### Detect. Explain. Prevent.

**Autonomous Financial Risk Intelligence Agent** · Hackathon Track 2: AI Risk Manager

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Python](https://img.shields.io/badge/python-3.12-3776ab) ![React](https://img.shields.io/badge/react-18-61dafb) ![Data](https://img.shields.io/badge/data-100%25%20synthetic-orange)

![Overview dashboard](docs/screenshots/01-overview.png)

</div>

> ⚠️ **Prototype.** RiskShield AI runs on **synthetic demonstration data**. It is not a production-certified banking or fraud system. Risk scores are *risk indicators*, not calibrated fraud probabilities. The agents only *recommend*; this project never controls real accounts or payments.

## The problem

Risk teams drown in alerts. Most tools either hide behind an opaque score ("why was this blocked?") or fire static rules that flag every large purchase. Analysts need to know **what is risky, why, and what to do next**, quickly, and a human must stay in charge of consequential actions.

## The solution

RiskShield AI scores every transaction against **that customer's own behaviour**, explains the score in plain language with evidence, and recommends a proportionate action. Four cooperating agents run for every transaction, and any high-impact action waits for a human decision that is written to an audit log.

| Capability | What it does |
|---|---|
| **Hybrid risk engine** | Transparent weighted rules + Isolation Forest anomaly model → score 0 to 100 (Low 0-29, Medium 30-69, High 70-100) |
| **Four agents** | Detection → Risk Assessment → Explanation → Response, with a real orchestrator and per-step timing |
| **Explainable AI** | Every transaction shows each factor, its points, its evidence, and counterfactuals ("below Medium if the amount ≤ $X") |
| **Live simulator** | 8 scenarios plus a custom builder; watch the agents work and the dashboard update |
| **Risk Scenario Lab** | What-if sliders with instant re-scoring and a lockable baseline for before/after comparison |
| **Alerts & cases** | Triage, notes, human approve/reject with confirmation, full audit log |
| **AI Copilot** | Deterministic local engine over live data; optional LLM wording (clearly labelled) |
| **Reports** | Executive and risk-assessment PDFs, transaction CSV/PDF/JSON/MD, investigation PDFs |
| **Impact analytics** | Metrics tagged *calculated*, *estimate* or *simulated*. Flagged value is never called "confirmed fraud prevented" |

## Screenshots

| Live simulator | Risk Scenario Lab |
|---|---|
| ![Simulator](docs/screenshots/05-simulator.png) | ![Scenario Lab](docs/screenshots/06-scenario-lab.png) |
| **Alerts & cases** | **AI Copilot** |
| ![Alerts](docs/screenshots/07-alerts.png) | ![Copilot](docs/screenshots/08-copilot.png) |
| **Risk Intelligence** | **Agents** |
| ![Risk Intelligence](docs/screenshots/03-risk-intelligence.png) | ![Agents](docs/screenshots/04-agents.png) |

Screenshots are real captures of the running app (headless Chrome) on the seeded synthetic data. A light theme is also available (`docs/screenshots/11-overview-light.png`).

## Architecture

```mermaid
flowchart LR
  UI["React + TS + Tailwind<br/>10 pages"] -->|REST /api| API["FastAPI<br/>Pydantic validation"]
  API --> ORCH["Agent Orchestrator"]
  ORCH --> DET["1 Detection Agent<br/>features + signals + IsolationForest"]
  DET --> RISK["2 Risk Assessment Agent<br/>weights + score + level"]
  RISK --> EXP["3 Explanation Agent<br/>evidence + counterfactuals"]
  EXP --> RESP["4 Response Agent<br/>action + human approval gate"]
  RESP --> DB[("SQLite<br/>transactions, alerts,<br/>agent runs, audit log")]
  API --> DB
  EXP -.optional.-> LLM["Gemini / OpenAI<br/>wording only"]
  API --> REP["Reports: PDF / CSV"]
  API --> COP["Copilot intent engine"]
```

```mermaid
sequenceDiagram
  participant A as Analyst
  participant S as Simulator / API
  participant O as Orchestrator
  participant DB as Database
  A->>S: submit transaction
  S->>O: analyze(txn, customer history)
  O->>O: Detection → Assessment → Explanation → Response
  O->>DB: save score, factors, agent trace, audit entry
  O-->>S: score 0-100 + explanation + action
  S-->>A: result (alert if action ≠ approve)
  A->>DB: approve / reject (human decision, audited)
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · scoring weights: [docs/SCORING.md](docs/SCORING.md).

## Quick start

**Requirements:** Python 3.12+, Node 20+ (Node 22 used in CI).

```bash
# 1. Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt

# 2. Frontend (build once; FastAPI then serves it)
cd frontend && npm ci && npm run build && cd ..

# 3. Run (seeds ~9k synthetic transactions and trains the model on first start, takes a few seconds)
cd backend && uvicorn app.main:app --port 8000
# open http://localhost:8000      (API docs: http://localhost:8000/docs)
```

**Dev mode with hot reload:** run the backend as above, then `cd frontend && npm run dev` (Vite proxies `/api` to port 8000, UI on http://localhost:5173).

**Docker:** `docker compose up --build` → http://localhost:8000. *(The Dockerfile is exercised by the CI workflow; it was not built in the authoring sandbox, which had no Docker daemon.)*

**Tests:** `python -m pytest` (backend) and `cd frontend && npm test` (frontend). **Evaluation:** `python scripts/evaluate.py`.

## Environment variables

See [`.env.example`](.env.example). Everything is optional.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///backend/storage/riskshield.db` | Database |
| `CORS_ORIGINS` | localhost origins | Comma-separated allowed origins |
| `AUTO_SEED` / `DEMO_SEED` | `true` / `42` | Seed synthetic data on first start / RNG seed |
| `GEMINI_API_KEY`, `OPENAI_API_KEY` | empty | Optional LLM wording for explanations and Copilot |

No key is needed. **The LLM adapter is tested only against mocked HTTP responses, not against the live provider APIs.** Scores, factors and actions never depend on an LLM, and LLM-written text is always labelled.

## API

Interactive Swagger UI at `/docs` (OpenAPI at `/openapi.json`). All routes are under `/api`.

| Area | Endpoints |
|---|---|
| System | `GET /health`, `GET /settings`, `GET /demo/status`, `POST /demo/reset` |
| Analytics | `GET /dashboard`, `GET /analytics/risk-intelligence`, `GET /analytics/impact` |
| Transactions | `GET /transactions` (filters, sort, paging), `GET /transactions/{id}`, `POST /transactions`, `POST /transactions/{id}/analyze`, `POST /transactions/upload` (CSV) |
| Scoring | `POST /risk/score`, `POST /whatif` |
| Agents | `POST /agents/run`, `GET /agents/info`, `GET /agents/runs`, `GET /agents/runs/{id}` |
| Simulator | `GET /customers`, `GET /simulator/scenarios`, `POST /simulator/run` |
| Alerts | `GET /alerts`, `GET /alerts/{id}`, `PATCH /alerts/{id}/status`, `POST /alerts/{id}/notes`, `POST /alerts/{id}/decision`, `GET /audit` |
| Copilot | `POST /copilot` |
| Reports | `GET /reports/transactions.csv`, `/reports/executive.pdf`, `/reports/risk-assessment.pdf`, `/reports/transaction/{id}?format=pdf|json|md`, `/reports/investigation/{alert_id}.pdf` |

Invalid input returns `422` with field-level messages; unknown ids return `404`.

## Dataset

Fully synthetic and reproducible (`backend/app/synthetic.py`): 120 fictional customers over 90 days, ~9k transactions, fixed seed. It includes **hard negatives** (a legitimate large purchase, a holiday abroad, a small new payee) and six injected anomaly types, about 30% of them deliberately subtle. Ground-truth labels exist only in the synthetic data and are used for evaluation, never for scoring.

- Regenerate the CSV: `python scripts/generate_dataset.py` → `data/synthetic_transactions.csv`
- Try the upload flow with `data/sample_upload.csv` (Transactions page → Upload CSV). Rows are validated individually and errors reported per row.
- Reset to a clean seeded state any time: Settings → Reset demo data.

## ML evaluation (measured, not claimed)

Reproduce with `python scripts/evaluate.py`. Protocol: chronological 50/20/30 train/validation/test split; the Isolation Forest is fitted unsupervised on train only; behavioural features use only strictly earlier history; the test split is evaluated once. Test set: 2,727 transactions, 171 labelled anomalies.

| System | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|---|
| Static rule baseline (>3× typical or ≥ $5k) | 0.468 | 0.520 | 0.493 | 0.040 | n/c | n/c |
| Isolation Forest only | 0.941 | 0.655 | 0.772 | 0.003 | 0.975 | 0.865 |
| Rules only | 0.859 | 0.462 | 0.601 | 0.005 | 0.957 | 0.770 |
| **Hybrid ≥ 30 (Medium+)** | 0.814 | 0.743 | **0.777** | 0.011 | 0.973 | 0.850 |
| Hybrid ≥ 70 (High only) | 1.000 | 0.187 | 0.315 | 0.000 | 0.973 | 0.850 |

`n/c` = not comparable (the baseline is a single yes/no decision). Full table with confidence intervals and per-anomaly-type recall: [docs/EVALUATION.md](docs/EVALUATION.md).

**Honest reading:**
- The hybrid beats the static baseline clearly (F1 0.777 vs 0.493).
- The hybrid's F1 is **essentially tied with the Isolation Forest alone** (0.777 vs 0.772, overlapping 95% intervals). Its benefits are *not* a higher F1: it adds recall at the documented fixed threshold (0.743 vs 0.655), and every flag comes with named factors and evidence that an opaque anomaly score cannot give.
- The High tier is conservative by design: no false positives, but only 18.7% of anomalies reach it.
- Subtle injected anomalies (large transfers and new beneficiaries that resemble normal behaviour) are mostly missed: recall 37% and 45%.
- The labels come from the same generator that made the data, so absolute numbers are **optimistic** relative to real banking data, and real fraud prevalence is far below the ~4% here, which would lower precision.

## Responsible AI & limitations

- Synthetic data only; not validated on real transactions; not a certified fraud system.
- Scores are indicators, not probabilities. Rule weights were set by hand.
- Human-in-the-loop: only an analyst's approve/reject resolves a case; "temporary hold" is a recommendation, not a bank action.
- No protected characteristics (age, gender, ethnicity, etc.) are used in scoring. Customer *segment* is shown for context but is not a model feature.
- Counterfactuals vary one factor at a time and hold the anomaly-model component constant; they are guidance, not guarantees.
- "Value at risk" means flagged value under review, not confirmed fraud or prevented loss.
- Single-node SQLite, no authentication or multi-tenant roles. The analyst name is a free-text label. Add real authN/authZ before any real use.
- No live deployment URL is provided. The app has not been deployed to a hosting service.

## Roadmap

Authentication and roles · four-eyes approval for holds · feedback loop that learns from analyst decisions · drift monitoring · graph features (shared beneficiaries, mule rings) · streaming ingestion · validation on a public benchmark dataset · live-API tests of the LLM adapter.

## Repository layout

```
backend/app/    FastAPI app: agents, scoring, features, simulator, services, reports, copilot
frontend/src/   React pages, components, tests
scripts/        evaluate.py, generate_dataset.py, init_db.py
tests/          86 backend tests (scoring, agents, API, simulator, validation, LLM mocks, evaluation)
docs/           architecture, scoring, evaluation, submission, pitch script, judge Q&A, screenshots
data/           synthetic_transactions.csv, sample_upload.csv
.github/        CI workflow
```

## License

[MIT](LICENSE)
