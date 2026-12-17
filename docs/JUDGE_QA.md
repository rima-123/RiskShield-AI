# Judge Q&A

Answers are consistent with the measured results in [EVALUATION.md](EVALUATION.md). All data is synthetic.

**1. What problem does RiskShield AI solve?**
Alert fatigue and opaque risk decisions. It scores each transaction against the customer's own behaviour, explains why, and recommends a proportionate action with a human in control.

**2. Why a hybrid of rules and ML?**
Rules are transparent and encode known patterns; the Isolation Forest catches unusual combinations the rules do not name. Together they gave higher recall at the documented threshold (0.743) than the Isolation Forest alone at its tuned threshold (0.655), while every flag keeps named factors.

**3. Does the hybrid beat the Isolation Forest alone?**
Not on F1: 0.777 vs 0.772, with overlapping confidence intervals. It beats the static baseline clearly (0.493). Its value is recall at a fixed threshold and explainability. We state this rather than hide it.

**4. How do you know the metrics are not leaked or inflated?**
Chronological 50/20/30 split; the model is fitted unsupervised on train only; features use strictly earlier history; the one tunable threshold (Isolation-Forest-only) was chosen on validation; the test split is evaluated once. Caveat: labels come from our own generator, so absolute numbers are optimistic.

**5. Why synthetic data?**
No real customer data is appropriate for a hackathon, and synthetic data lets us inject labelled anomalies and hard negatives reproducibly (fixed seed). The cost is that results do not transfer automatically to real banks.

**6. What are the "hard negatives"?**
Legitimate but unusual behaviour: a large planned purchase, a holiday abroad, a small new payee, a late-evening purchase. They test that the system does not flag everything unusual.

**7. What does the score mean? Is it a probability?**
No. It is a 0-100 risk indicator (Low <30, Medium 30-69, High ≥70). It is not calibrated to a fraud probability.

**8. How is it explainable?**
Each transaction lists factors with points and evidence, a plain-language explanation, and counterfactuals such as the largest amount that would stay below Medium. The ML part is shown as one labelled factor.

**9. Are the counterfactuals guaranteed?**
No. They change one thing at a time and hold the anomaly-model component constant; they are guidance.

**10. What makes it "agentic"?**
Four agents with separate responsibilities pass structured outputs through an orchestrator; each is timed and traced; the Response Agent chooses between approve, verify, review and hold and decides when to involve a human. It is deterministic, not an LLM free-for-all, which makes it auditable.

**11. Is an LLM required?**
No. The core works with no key. An optional Gemini/OpenAI adapter can rephrase explanations and Copilot answers; it is always labelled, and scores never depend on it. It has been tested with mocked responses only, not live APIs.

**12. How does the human stay in control?**
Only an analyst's approve/reject can resolve an alert. A "temporary hold" is a recommendation flagged as needing human approval, and decisions are audited with the analyst name and note.

**13. Does it control real accounts or money?**
No. It is a prototype and never moves or blocks real funds.

**14. What about bias and protected attributes?**
No protected characteristics are inputs to scoring; customer segment is displayed only. We have not run a fairness audit on real data, and hand-set weights could still encode proxy effects, which would need review before real use.

**15. What are the weakest results?**
Subtle anomalies: large transfers resembling normal behaviour (recall 0.37) and new-beneficiary transfers (0.45). Only 18.7% of anomalies reach the High tier, which is conservative on purpose (0 false positives there).

**16. How would it behave on real data with low fraud prevalence?**
Precision would fall, because our test set has about 6% positives while real fraud is far rarer. We would need re-calibration, tighter thresholds and analyst-feedback learning.

**17. How does the simulator work and is it "real"?**
It builds scripted transactions for a synthetic customer and sends them through the same pipeline as any other transaction. The scores, alerts and dashboard changes are real computations on the database; the scenarios are synthetic.

**18. What is "value at risk" on the dashboard?**
Value of flagged transactions with unresolved alerts: exposure under review. It is not confirmed fraud or prevented loss, and the impact page labels each metric as calculated, estimate or simulated.

**19. What stops bad input or abuse?**
Pydantic validation (422 with field messages), parameterised SQL, upload size and row limits with per-row errors, CSV formula-injection neutralisation on export, configurable CORS and an audit log. There is no authentication yet.

**20. Why no authentication?**
Out of scope for a time-boxed prototype. It is first on the roadmap; the analyst name is a free-text label today.

**21. How do you handle a brand-new customer?**
Cold-start mode: per-type fallback baselines and rule points scaled ×0.6, so a new customer's first normal transaction is not treated as extreme. We found and fixed a bug here during the build.

**22. How scalable is it?**
Single-node SQLite is fine for the demo (about 9k rows scored in ~1.5 s at seeding; a single transaction takes under 10 ms). Scaling would mean a production database, streaming ingestion and cached customer profiles.

**23. How can we reproduce your results?**
`python scripts/evaluate.py` regenerates the data from seed 42 and rewrites the tables; `python -m pytest` runs the 86 backend tests; `cd frontend && npm test` runs the 12 frontend tests.

**24. What testing did you do?**
Backend tests for scoring, features, agents, simulator, API integration, validation, the LLM adapter (mocked) and evaluation; frontend type-check, build and component tests; and a headless-browser pass over every page with no console errors. Not done: load testing, a live-LLM test, and a local Docker build.

**25. What would you build next?**
Authentication and roles, a feedback loop from analyst decisions, drift monitoring, graph features for mule rings, and validation on a public benchmark dataset.

**26. Is there a live demo link?**
No hosted deployment exists; run it locally or with Docker (see README).
