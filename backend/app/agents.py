"""Four cooperating agents and the orchestrator that coordinates them.

    Detection Agent  ->  Risk Assessment Agent  ->  Explanation Agent  ->  Response Agent

Each agent consumes the shared `AgentContext`, adds its own output and returns a small summary. The
orchestrator times every step and records the execution trace so the UI can show the timeline.
Agents are deterministic; the Explanation Agent can optionally ask an LLM to polish the wording.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from . import llm
from .features import Profile, compute_features, to_vector
from .scoring import RiskModel, combine, counterfactuals, detect_signals

DISCLAIMER = "Synthetic demo data. Scores are risk indicators, not calibrated fraud probabilities."

ACTIONS = {
    "approve": "Approve",
    "request_verification": "Request additional verification",
    "manual_review": "Escalate for manual review",
    "temporary_hold": "Recommend temporary hold",
}


@dataclass
class AgentContext:
    txn: dict[str, Any]
    profile: Profile
    model: RiskModel | None
    extra: dict[str, Any] | None = None
    precomputed_features: dict[str, Any] | None = None
    precomputed_ml: float | None = None
    use_llm: bool = False
    full_detail: bool = True  # counterfactuals etc. (skipped for low-risk batch rows)
    # filled by agents
    features: dict[str, Any] = field(default_factory=dict)
    ml_score: float = 0.0
    signals: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    explanation: dict[str, Any] = field(default_factory=dict)
    action: dict[str, Any] = field(default_factory=dict)


# ----------------------------------------------------------------------------- agents
class DetectionAgent:
    name = "Detection Agent"
    role = "Builds behavioural features from the customer's history, runs the Isolation Forest and detects anomaly signals."

    def run(self, ctx: AgentContext) -> dict[str, Any]:
        f = ctx.precomputed_features or compute_features(ctx.txn, ctx.profile, ctx.extra)
        if ctx.precomputed_ml is not None:
            ml = ctx.precomputed_ml
        elif ctx.model is not None and ctx.model.fitted:
            ml = ctx.model.ml_scores([to_vector(f)])[0]
        else:
            ml = 0.0
        ctx.features, ctx.ml_score = f, float(ml)
        ctx.signals = detect_signals(f)
        n = len(ctx.signals)
        summary = (f"{n} behavioural signal{'s' if n != 1 else ''} detected; anomaly model score {ml:.0f}/100 "
                   f"(baseline from {f['baseline_n']} earlier transactions).")
        return {"summary": summary, "signals": [s["label"] for s in ctx.signals], "ml_score": round(ml, 1),
                "history_size": f["baseline_n"], "cold_start": bool(f["cold_start"])}


class RiskAssessmentAgent:
    name = "Risk Assessment Agent"
    role = "Weighs each signal with transparent business rules, adds the ML component and assigns the 0-100 score and severity."

    def run(self, ctx: AgentContext) -> dict[str, Any]:
        ctx.result = combine(ctx.features, ctx.ml_score)
        r = ctx.result
        pts_sum = sum(x["points"] for x in r["factors"]) or 1.0
        for fac in r["factors"]:
            fac["share"] = round(fac["points"] / pts_sum * 100, 1)
        top = r["factors"][0]["label"] if r["factors"] else "none"
        return {"summary": f"Risk score {r['score']:.0f}/100 ({r['level'].upper()}). Largest contributor: {top}.",
                "score": r["score"], "level": r["level"], "rule_points": r["rule_points"], "ml_points": r["ml_points"],
                "factors": [{"key": x["key"], "label": x["label"], "points": x["points"]} for x in r["factors"]]}


_CLAUSES = {
    "amount_deviation": lambda f: f"its amount (${f['amount']:,.2f}) is {f['ratio']:.1f}x the customer's typical {f['transaction_type'].replace('_', ' ')} (${f['baseline_mean']:,.2f})",
    "burst": lambda f: f"{f['burst_10m']} other transaction{'s were' if f['burst_10m'] != 1 else ' was'} made in the last 10 minutes",
    "new_beneficiary": lambda f: f"the beneficiary ({f['beneficiary']}) is new to this customer",
    "large_new_beneficiary": lambda f: "the amount is unusually large for a first-time beneficiary",
    "international": lambda f: f"it was made in {f['city']}, {f['country']}, outside the customer's home country",
    "unusual_location": lambda f: f"{f['city']} is a location the customer has not used before",
    "failed_attempts": lambda f: f"{f['failed_24h']} failed attempts were recorded within 24 hours",
    "risky_merchant": lambda f: f"the merchant category ({f['category'].replace('_', ' ')}) carries higher risk",
    "odd_timing": lambda f: f"it occurred at {f['hour']:02d}:00, outside the customer's usual hours",
    "new_category": lambda f: f"the customer has never spent in '{f['category'].replace('_', ' ')}' before",
    "ml_anomaly": lambda f: "the overall combination of features is statistically unusual compared with the training data",
}


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + (", and " if len(items) > 2 else " and ") + items[-1]


class ExplanationAgent:
    name = "Explanation Agent"
    role = "Turns the calculated factors into a grounded natural-language explanation with evidence and counterfactuals."

    def run(self, ctx: AgentContext) -> dict[str, Any]:
        f, r = ctx.features, ctx.result
        factors = r["factors"]
        top = [x for x in factors if x["points"] >= 3][:4]
        clauses = [_CLAUSES[x["key"]](f) for x in top if x["key"] in _CLAUSES]
        score = f"{r['score']:.0f}/100"
        if r["level"] == "high":
            text = f"This transaction is rated HIGH risk ({score}) and should be held for human review because {_join(clauses)}."
        elif r["level"] == "medium":
            text = f"This transaction is rated MEDIUM risk ({score}) and needs additional checks because {_join(clauses)}."
        else:
            text = f"This transaction is rated LOW risk ({score}) and is consistent with the customer's normal behaviour."
            if clauses:
                text += f" Minor observation: {_join(clauses)}."
        limitations = [
            "The score is a risk indicator for prioritising review, not a calibrated probability of fraud.",
            "Counterfactuals change one factor at a time and hold the anomaly-model component constant.",
        ]
        if f["cold_start"]:
            limitations.insert(0, f"Only {f['baseline_n']} earlier transactions exist for this customer, so behavioural baselines are weak and deviation signals are down-weighted.")
        if ctx.txn.get("is_synthetic", True):
            limitations.append("Based on synthetic demonstration data.")
        source = "local"
        if ctx.use_llm and llm.available() and ctx.full_detail:
            facts = {"score": r["score"], "level": r["level"], "factors": [{"label": x["label"], "points": x["points"], "evidence": x["evidence"]} for x in factors],
                     "amount": f["amount"], "type": f["transaction_type"], "local_explanation": text}
            import json
            polished = llm.complete("Rewrite this risk explanation for a fraud analyst in 2-3 sentences, using only these facts:\n" + json.dumps(facts))
            if polished:
                text, source = polished, "llm"
        cf = counterfactuals(f, r) if (ctx.full_detail and r["level"] != "low") else {"changes": [], "amount_limits": None}
        ctx.explanation = {"text": text, "source": source, "evidence": [x["evidence"] for x in factors],
                           "limitations": limitations, "counterfactuals": cf}
        return {"summary": f"Explanation generated from {len(factors)} factor(s) ({'LLM-polished' if source == 'llm' else 'deterministic local engine'}).",
                "text": text, "source": source, "counterfactuals": len(cf["changes"])}


class ResponseAgent:
    name = "Response Agent"
    role = "Recommends a proportionate action. High-impact actions are only recommendations that require human approval."

    def run(self, ctx: AgentContext) -> dict[str, Any]:
        s, lvl = ctx.result["score"], ctx.result["level"]
        if s < 30:
            key, why, steps = "approve", "No meaningful risk signals; allow normally.", ["No analyst action required."]
        elif s < 50:
            key, why = "request_verification", "Moderate risk; confirm the customer's intent before treating as normal."
            steps = ["Send a step-up verification request (simulated).", "Auto-close the alert if the customer confirms."]
        elif s < 70:
            key, why = "manual_review", "Elevated risk with several signals; an analyst should review the evidence."
            steps = ["Assign to the review queue.", "Check the customer's recent activity and beneficiary details."]
        else:
            key, why = "temporary_hold", "High risk with multiple strong signals; recommend pausing the payment until a human decides."
            steps = ["Recommend a temporary hold (needs analyst approval).", "Contact the customer via a verified channel.", "Escalate if unreachable or the customer denies the activity."]
        needs_human = key != "approve"
        ctx.action = {"action": key, "label": ACTIONS[key], "rationale": why, "next_steps": steps,
                      "requires_human_approval": needs_human, "alert_required": needs_human, "severity": lvl,
                      "note": "Recommendation only. No real bank account or payment is controlled by this prototype."}
        return {"summary": f"Recommended: {ACTIONS[key]}" + (" (human approval required)." if needs_human else "."),
                "action": key, "requires_human_approval": needs_human}


# ----------------------------------------------------------------------------- orchestrator
class Orchestrator:
    """Runs the agents in order, times them and returns a complete analysis."""

    def __init__(self, model: RiskModel | None):
        self.model = model
        self.agents = [DetectionAgent(), RiskAssessmentAgent(), ExplanationAgent(), ResponseAgent()]

    def analyze(self, txn: dict[str, Any], profile: Profile, *, extra: dict[str, Any] | None = None,
                precomputed_features: dict[str, Any] | None = None, precomputed_ml: float | None = None,
                use_llm: bool = False, full_detail: bool = True, record_steps: bool = True) -> dict[str, Any]:
        ctx = AgentContext(txn=txn, profile=profile, model=self.model, extra=extra,
                           precomputed_features=precomputed_features, precomputed_ml=precomputed_ml,
                           use_llm=use_llm, full_detail=full_detail)
        steps: list[dict[str, Any]] = []
        t_all = time.perf_counter()
        for agent in self.agents:
            t0 = time.perf_counter()
            out = agent.run(ctx)
            ms = (time.perf_counter() - t0) * 1000
            if record_steps:
                steps.append({"agent": agent.name, "role": agent.role, "status": "completed",
                              "duration_ms": round(ms, 2), "summary": out["summary"], "output": out})
        total = (time.perf_counter() - t_all) * 1000
        keep = ("amount", "baseline_mean", "baseline_std", "baseline_n", "ratio", "z", "cold_start", "burst_10m", "burst_1h",
                "failed_24h", "new_beneficiary", "international", "new_city", "risky_category", "night_rare", "hour")
        return {
            "features": ctx.features, "ml_score": ctx.ml_score, "result": ctx.result,
            "explanation": ctx.explanation, "action": ctx.action, "steps": steps, "total_ms": round(total, 2),
            "analysis": {"features": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in ctx.features.items() if k in keep},
                         "evidence": ctx.explanation["evidence"], "limitations": ctx.explanation["limitations"],
                         "counterfactuals": ctx.explanation["counterfactuals"], "explanation_source": ctx.explanation["source"],
                         "action": ctx.action, "ml_points": ctx.result["ml_points"]},
        }
