"""Risk scoring engine: thresholds, rules, determinism, counterfactuals, fairness."""
from datetime import datetime

import pytest

from app.features import ML_FEATURE_NAMES, compute_features, to_vector
from app.scoring import HIGH_MIN, LOW_MAX, ML_WEIGHT, combine, counterfactuals, detect_signals, risk_level

from conftest import make_txn


@pytest.mark.parametrize("score,level", [(0, "low"), (29.9, "low"), (30, "medium"), (69.9, "medium"), (70, "high"), (100, "high")])
def test_risk_level_boundaries(score, level):
    assert risk_level(score) == level
    assert (LOW_MAX, HIGH_MIN) == (30, 70)


def score(profile, ml=0.0, **kw):
    f = compute_features(make_txn(**kw), profile)
    return f, combine(f, ml)


def test_normal_purchase_is_low(profile):
    _, r = score(profile)
    assert r["level"] == "low" and r["score"] < 10 and r["factors"] == []


def test_large_amount_raises_score(profile):
    _, small = score(profile, amount=60)
    _, big = score(profile, amount=900)
    assert big["score"] > small["score"]
    assert any(f["key"] == "amount_deviation" for f in big["factors"])


def test_new_beneficiary_large_foreign_night_is_high(profile):
    f, r = score(profile, amount=6000, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-NEW",
                 location="Lagos", country="Nigeria", timestamp=datetime(2026, 2, 10, 3, 0))
    keys = {x["key"] for x in r["factors"]}
    assert {"amount_deviation", "new_beneficiary", "large_new_beneficiary", "international", "odd_timing"} <= keys
    assert r["level"] == "high"


def test_known_beneficiary_not_flagged_as_new(profile):
    f, _ = score(profile, amount=320, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-1001")
    assert f["new_beneficiary"] == 0


def test_velocity_burst_detected(profile):
    from datetime import timedelta
    t = datetime(2026, 2, 10, 13, 0)
    for i in range(4):
        profile.update(make_txn(timestamp=t - timedelta(minutes=8 - i), amount=40))
    f, r = score(profile, amount=40)
    assert f["burst_10m"] >= 3
    assert any(x["key"] == "burst" for x in r["factors"])


def test_failed_attempts_signal(profile):
    from datetime import timedelta
    t = datetime(2026, 2, 10, 13, 0)
    for i in range(2):
        profile.update(make_txn(timestamp=t - timedelta(minutes=30 - i), status="failed"))
    f, r = score(profile, status="failed")
    assert f["failed_24h"] == 3
    assert any(x["key"] == "failed_attempts" for x in r["factors"])


def test_failed_attempts_do_not_shape_baseline(profile):
    n = profile.n_debit
    profile.update(make_txn(status="failed", amount=99999))
    assert profile.n_debit == n


def test_cold_start_downweights(profile):
    from app.features import Profile
    kw = dict(amount=900, transaction_type="transfer", beneficiary="BEN-X", merchant_category="transfer")
    warm_f = compute_features(make_txn(**kw), profile)
    cold_f = dict(warm_f, cold_start=1)  # identical evidence, but history is thin
    assert combine(cold_f, 0)["rule_points"] < combine(warm_f, 0)["rule_points"]
    brand_new = compute_features(make_txn(**kw), Profile("Austin", "United States"))
    assert brand_new["cold_start"] == 1 and brand_new["baseline_mean"] == 400.0


def test_score_is_sum_of_factor_points_and_bounded(profile):
    f, r = score(profile, ml=80, amount=9000, location="Lagos", country="Nigeria", merchant_category="crypto_exchange")
    assert 0 <= r["score"] <= 100
    assert r["score"] == pytest.approx(min(100, sum(x["points"] for x in r["factors"])), abs=0.11)
    ml = [x for x in r["factors"] if x["key"] == "ml_anomaly"][0]
    assert ml["points"] == pytest.approx(ML_WEIGHT * 80, abs=0.1)


def test_deterministic(profile):
    a = score(profile, amount=700)[1]
    b = score(profile, amount=700)[1]
    assert a == b


def test_no_protected_characteristics_in_features(profile):
    f = compute_features(make_txn(), profile)
    banned = {"name", "gender", "age", "race", "religion", "segment", "nationality", "ethnicity"}
    assert not banned & set(f)
    assert not banned & set(ML_FEATURE_NAMES)
    assert len(to_vector(f)) == len(ML_FEATURE_NAMES)


def test_counterfactuals_lower_the_score(profile):
    f, r = score(profile, amount=6000, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-NEW")
    cf = counterfactuals(f, r)
    assert cf["changes"], "expected counterfactual suggestions"
    assert all(c["delta"] <= 0 for c in cf["changes"])
    lim = cf["amount_limits"]
    assert lim is not None
    if lim["below_high"] and lim["below_medium"]:
        assert lim["below_medium"] <= lim["below_high"]


def test_signals_have_evidence(profile):
    f = compute_features(make_txn(amount=900, location="Lagos", country="Nigeria"), profile)
    sigs = detect_signals(f)
    assert sigs and all(s["evidence"] for s in sigs)


def test_salary_credit_not_amount_flagged(profile):
    _, r = score(profile, amount=2500, transaction_type="salary", merchant_category="salary")
    assert r["level"] == "low"
