# 5-minute pitch script: RiskShield AI

**Tagline:** Detect. Explain. Prevent.
Speak at a relaxed pace (about 130 words per minute). Numbers below are measured values from `docs/EVALUATION.md` on synthetic data; re-check them if you regenerate the data.

## Before you record
- Start the app (`cd backend && uvicorn app.main:app --port 8000`), open http://localhost:8000 at 1440×900 browser width, dark theme.
- Click Settings → Reset demo data once so the numbers are fresh, then return to **Overview**.
- Recording: use the OS screen recorder (macOS Cmd+Shift+5, Windows Win+G, or OBS). Record the browser window only, mic on, notifications off, zoom 100%.
- Keep this script on a second screen. Pre-open nothing else; you will navigate with the sidebar.

## 0:00 – 0:30 · Problem and hook  *(screen: Overview, hero visible)*
"Every day banks flag thousands of transactions. Most are fine. Some are not. Analysts get a pile of alerts and often an opaque score that cannot say *why*. Customers get blocked for buying something big, and real attacks hide in the noise. What if the system explained itself, and a human always stayed in charge?"

## 0:30 – 1:00 · Introduction  *(screen: hero → agent pipeline panel)*
"This is RiskShield AI, our Track 2 AI Risk Manager. Four cooperating agents (Detection, Risk Assessment, Explanation and Response) score every transaction against that customer's own behaviour, explain the result in plain language, and recommend a proportionate action. It runs entirely on synthetic data, needs no AI API key, and is a prototype, not a certified banking system."

## 1:00 – 1:45 · Executive dashboard  *(screen: Overview, scroll slowly)*
"Everything here is computed live from the database. These KPIs show transactions analysed, risk levels, and *value at risk*, which is flagged value under review, not confirmed fraud. The AI summary is written from the same data. Here's the risk distribution, the trend, and the top risk factors. Notice 'Anomaly model' is excluded from this ranking so the named rules stay visible."
*Show: KPI row → summary card → distribution donut → top factors → recent suspicious list.*

## 1:45 – 3:00 · Live simulation  *(screen: Live Simulator)*
"Let's attack it. I'll choose **Possible account takeover**: three failed transfers to a new payee, from abroad, at night, then a very large transfer." *Click the scenario, then Submit.*
"Watch the four agents run in order, each timed. Detection finds the signals; Risk Assessment scores it; Explanation writes why; Response recommends a temporary hold, and because that is high-impact it says **human approval required**."
*Point at the sequence bars: risk escalates with each step and ends near 100 (exact values depend on the customer chosen).* "The score escalates as the pattern builds. The dashboard counters at the top just changed, and an alert was created."
*Click the alert banner → Alerts & Cases.* "The case is waiting for an analyst. I decide, not the AI." *Click Approve/Reject → confirm modal → confirm.* "That decision is now in the audit log."
*Optional if time: run **Normal grocery purchase** → low risk, no alert.*

## 3:00 – 3:45 · Explainability and what-if  *(screen: Full analysis drawer, then Risk Scenario Lab)*
"Every score breaks down into factors with points and evidence." *Open the transaction drawer.* "And counterfactuals: this would drop below Medium if the beneficiary were known, or if the amount stayed under a stated limit."
*Open Risk Scenario Lab. Click **Takeover-like pattern**, then Lock as baseline, then drag the amount slider down and switch beneficiary to Known.* "Same engine, instant re-scoring, with the baseline for comparison. Analysts can test policy and customers can understand outcomes."

## 3:45 – 4:30 · Architecture, ML and evaluation  *(screen: Risk Intelligence, scroll to evaluation table)*
"Under the hood: React and FastAPI, an Isolation Forest plus weighted explainable rules. Score equals rule points plus a quarter of the anomaly score. We evaluated on a chronological split with no leakage. Against a static rule baseline, F1 goes from 0.49 to 0.78, and false positive rate from 4% to 1.1%. To be straight with you: the hybrid is essentially tied with the Isolation Forest alone on F1. What it adds is higher recall at a fixed threshold and an explanation for every flag. Subtle anomalies are still missed, and the labels are synthetic, so real-world numbers will be lower."

## 4:30 – 5:00 · Impact, responsible AI, close  *(screen: Overview or Reports)*
"Impact numbers are labelled calculated, estimated or simulated, and we never call flagged value 'fraud prevented'. Humans approve high-impact actions, every action is audited, no protected attributes are used, and reports export as PDF or CSV. RiskShield AI: **Detect. Explain. Prevent.** Thank you."

## Pages and scenarios to show (checklist)
Overview → Live Simulator (account takeover; optionally normal grocery) → Alerts & Cases (decision + audit) → transaction drawer → Risk Scenario Lab → Risk Intelligence (evaluation) → optionally Reports and Copilot ("What are the riskiest transactions?").

## If something goes wrong on camera
Settings → Reset demo data restores a clean state in about two seconds. If a number differs from this script, say the number you see; do not read stale figures.
