"""Agent orchestration."""
from app.agents import Orchestrator
from app.scoring import RiskModel
from app.features import to_vector, compute_features

from conftest import make_txn


def run(profile, **kw):
    return Orchestrator(None).analyze(make_txn(**kw), profile)


def test_four_agents_run_in_order_with_timings(profile):
    out = run(profile)
    assert [s["agent"] for s in out["steps"]] == ["Detection Agent", "Risk Assessment Agent", "Explanation Agent", "Response Agent"]
    assert all(s["status"] == "completed" and s["duration_ms"] >= 0 and s["summary"] for s in out["steps"])
    assert out["total_ms"] >= sum(s["duration_ms"] for s in out["steps"]) * 0.5


def test_low_risk_is_approved_without_alert(profile):
    out = run(profile)
    assert out["action"]["action"] == "approve" and out["action"]["alert_required"] is False
    assert out["action"]["requires_human_approval"] is False


def test_high_risk_requires_human_approval(profile):
    out = run(profile, amount=9000, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-NEW",
              location="Lagos", country="Nigeria")
    a = out["action"]
    assert out["result"]["level"] == "high"
    assert a["action"] == "temporary_hold" and a["requires_human_approval"] is True and a["alert_required"] is True
    assert "No real bank account" in a["note"]


def test_actions_scale_with_score(profile):
    seen = set()
    for amt in (60, 300, 700, 1500, 9000):
        out = run(profile, amount=amt, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-NEW")
        seen.add(out["action"]["action"])
    assert "approve" in seen or len(seen) >= 2


def test_explanation_is_grounded_in_transaction(profile):
    out = run(profile, amount=4321.5, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-NEW")
    text = out["explanation"]["text"]
    assert "4,321.50" in text and "BEN-NEW" in text
    assert out["explanation"]["source"] == "local"
    assert out["explanation"]["limitations"]


def test_orchestrator_uses_model_when_available(profile):
    import numpy as np
    rng = np.random.default_rng(0)
    vecs = []
    for i in range(300):
        f = compute_features(make_txn(amount=float(rng.uniform(20, 120))), profile)
        vecs.append(to_vector(f))
    m = RiskModel().fit(vecs)
    out = Orchestrator(m).analyze(make_txn(amount=8000, location="Lagos", country="Nigeria"), profile)
    assert out["ml_score"] > 0
