# Hackathon submission: RiskShield AI

**Track 2: AI Risk Manager** · *Detect. Explain. Prevent.*
**Full title:** RiskShield AI – Autonomous Financial Risk Intelligence Agent

> Prototype on **synthetic data**. Not a production-certified banking system.

## Problem statement
Risk analysts face alert floods from rules that fire on every large payment, or from opaque scores that cannot say *why* something was flagged. That wastes analyst time, frustrates genuine customers and leaves real risk hidden in the noise. Regulators and customers also expect explainable decisions and human accountability.

## Solution overview
RiskShield AI scores every transaction against the customer's **own** behaviour and explains each score in plain language, with evidence and "what would lower this?" counterfactuals. Four cooperating agents (Detection, Risk Assessment, Explanation, Response) run for each transaction. Low-risk activity passes silently; risky activity raises an alert; high-impact actions (a temporary hold) always wait for a **human decision** that is written to an audit log.

## Why it is an AI agent system
The four agents have separate responsibilities, hand structured outputs to one another through a real orchestrator, are individually timed, and leave a stored trace. The Response Agent chooses *different actions* depending on the assessed risk and decides when to involve a human. This is a deterministic, auditable multi-agent pipeline; an LLM is optional and only rephrases text.

## Key features
Hybrid risk engine · four-agent pipeline with live timeline · explainable factors and counterfactuals · live simulator (8 scenarios + custom) · Risk Scenario Lab (what-if with baseline lock) · alerts and case management with notes and audit log · AI Copilot · financial impact analytics (calculated / estimate / simulated labels) · CSV upload with per-row validation · PDF/CSV/JSON/Markdown reports · light and dark themes.

## Technical architecture
React + TypeScript + Vite + Tailwind + Recharts + Framer Motion frontend; FastAPI + Pydantic + SQLAlchemy + SQLite backend; scikit-learn Isolation Forest plus weighted explainable rules; reportlab for PDFs; Docker, docker-compose and GitHub Actions CI. See [ARCHITECTURE.md](ARCHITECTURE.md) and the diagrams in the README.

## AI / ML approach
`score = min(100, Σ rule points + 0.25 × Isolation Forest score)`. Rules capture known risk patterns transparently; the unsupervised Isolation Forest catches combinations the rules do not name. Features use only a customer's strictly earlier history. Weights and thresholds are documented in [SCORING.md](SCORING.md).

## Evaluation (measured on synthetic data; reproduce with `python scripts/evaluate.py`)
Chronological split, test = 2,727 transactions with 171 labelled anomalies.

| System | Precision | Recall | F1 | FPR |
|---|---|---|---|---|
| Static rule baseline | 0.468 | 0.520 | 0.493 | 0.040 |
| Isolation Forest only | 0.941 | 0.655 | 0.772 | 0.003 |
| Hybrid ≥ 30 | 0.814 | 0.743 | 0.777 | 0.011 |

Hybrid ROC-AUC 0.973, PR-AUC 0.850. The hybrid clearly beats the static baseline but is only **tied** with the Isolation Forest on F1; its value is higher recall at a fixed documented threshold plus per-transaction explanations. Labels come from the synthetic generator, so numbers are optimistic. Details: [EVALUATION.md](EVALUATION.md).

## Business and financial impact
The impact page reports *calculated* values (flagged value, value under review, analyst decisions) separately from *estimates* and *simulated* figures, and never presents flagged value as confirmed fraud prevented. The practical benefit shown by the evaluation is fewer false alarms than a static rule at similar or better recall (FPR 0.011 vs 0.040 on the synthetic test set).

## Responsible AI
Human approval for high-impact actions · full audit log · no protected characteristics in scoring · scores labelled as indicators, not probabilities · explicit synthetic-data disclaimer in the UI · LLM output labelled and never used for scoring · honest limitations documented.

## Challenges actually encountered while building
1. **Cold-start inflation.** A generic $80 fallback baseline made brand-new customers' first transfers look 5×+ larger than "normal". Fixed with per-type fallback baselines and down-weighting cold-start rule points; a regression test covers it.
2. **Anomaly model dominated explanations.** The ML factor appeared in 100% of flagged transactions, drowning out the rule factors in "top factors" charts. It is now shown per transaction but excluded from the frequency ranking.
3. **Stale dashboard.** The synthetic generator skipped the current day, so "latest 24 h" views were empty. Fixed by including the last partial day.
4. **Audit-log typo** (`transaction_rejectd`) was caught by reading seeded history and fixed with explicit action names.
5. **Misleading scenario label.** The "unusual international" scenario was labelled High but measured 64.8 (Medium). After one attempt to make it score higher, we relabelled it Medium rather than tune the demo to the claim.
6. **Test assumption.** A test assumed a customer's home city; it failed until it looked the city up from the API.
7. **Hybrid did not beat the Isolation Forest on F1.** We report this instead of tuning against the test set.
8. **GitHub publishing.** The sandbox's GitHub token was invalid, so publishing required the user's authentication.

## Limitations
Synthetic data only; hand-set weights; no authentication; single-node SQLite; LLM adapter tested only with mocks; Docker image built by CI rather than verified locally; no live deployment URL.

## Future roadmap
Authentication and roles · analyst-feedback learning loop · drift monitoring · graph features for mule rings · streaming ingestion · validation on a public benchmark · live-API LLM tests.

## Google Form: "Project Objectives" (copy-paste)

> RiskShield AI (Track 2: AI Risk Manager) is an autonomous financial risk intelligence agent that detects suspicious transactions, explains why they are risky, and recommends how to prevent loss. Our objectives were: (1) detect risk by scoring every transaction against that customer's own behaviour with a hybrid of transparent rules and an Isolation Forest anomaly model, giving a 0-100 indicator; (2) explain every decision in plain language with named factors, evidence and counterfactuals, so analysts can trust and challenge it; (3) prevent harm by having four cooperating agents (Detection, Risk Assessment, Explanation, Response) recommend proportionate actions, while keeping a human in control of any high-impact step with a full audit log; and (4) be honest and reproducible: it runs entirely on seeded synthetic data, reports only measured metrics (hybrid F1 0.777 vs a static-rule baseline 0.493 on a held-out chronological test split, with limitations stated), and works with no external AI key. It includes a live simulator, a what-if Risk Scenario Lab, case management, an AI Copilot, reports and a React + FastAPI stack with Docker and CI. It is a prototype, not a production-certified banking system.
