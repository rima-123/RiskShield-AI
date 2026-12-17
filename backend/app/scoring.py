"""Transparent hybrid risk scoring.

score (0-100) = min(100, sum(rule points) + 0.25 * IsolationForest anomaly score (0-100))

* Rule points come from explicit, documented business rules (see docs/SCORING.md).
* The Isolation Forest is unsupervised; its raw score is calibrated against the TRAINING window
  (p50 -> 0, p99 -> 100) so that it behaves like a percentile-style "how unusual is this" signal.
* The result is a risk INDICATOR for prioritising human review. It is not a calibrated
  probability of fraud.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from .features import ML_FEATURE_NAMES, amount_features, to_vector

ML_WEIGHT = 0.25
LOW_MAX, HIGH_MIN = 30, 70  # 0-29 low, 30-69 medium, 70-100 high


def risk_level(score: float) -> str:
    return "high" if score >= HIGH_MIN else "medium" if score >= LOW_MAX else "low"


# ------------------------------------------------------------------ signals ("Detection")
def detect_signals(f: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the behavioural signals present in a transaction (no weighting here)."""
    s: list[dict[str, Any]] = []
    cur = lambda v: f"${v:,.2f}"  # noqa: E731
    if f["is_debit"] and f["ratio"] >= 2.0 and f["z"] >= 1.5:
        s.append({"key": "amount_deviation", "label": "Amount far above customer's norm", "value": round(f["ratio"], 2),
                  "evidence": f"{cur(f['amount'])} is {f['ratio']:.1f}x the customer's typical {f['transaction_type']} "
                              f"of {cur(f['baseline_mean'])} (z-score {f['z']:.1f})."})
    if f["burst_10m"] >= 2 or f["burst_1h"] >= 6:
        s.append({"key": "burst", "label": "Multiple rapid transactions", "value": f["burst_10m"],
                  "evidence": f"{f['burst_10m']} earlier transaction(s) in the last 10 minutes and "
                              f"{f['burst_1h']} in the last hour."})
    if f["new_beneficiary"]:
        s.append({"key": "new_beneficiary", "label": "New beneficiary", "value": 1,
                  "evidence": f"Beneficiary {f['beneficiary']} has never received a successful payment from this customer."})
        if f["ratio"] >= 3.0:
            s.append({"key": "large_new_beneficiary", "label": "Large transfer to a new beneficiary", "value": round(f["ratio"], 2),
                      "evidence": f"{f['ratio']:.1f}x the customer's usual transfer amount, sent to a first-time beneficiary."})
    if f["international"]:
        seen = "has previous activity there" if f["country_seen"] else "no earlier activity in that country"
        s.append({"key": "international", "label": "Transaction outside home country", "value": f["country"],
                  "evidence": f"Made in {f['city']}, {f['country']} ({seen})."})
    elif f["new_city"]:
        s.append({"key": "unusual_location", "label": "Unusual location", "value": f["city"],
                  "evidence": f"{f['city']} has not appeared in this customer's history."})
    if f["failed_24h"] >= 2:
        s.append({"key": "failed_attempts", "label": "Repeated failed transactions", "value": f["failed_24h"],
                  "evidence": f"{f['failed_24h']} failed attempts within 24 hours (including this one if it failed)."})
    if f["risky_category"]:
        s.append({"key": "risky_merchant", "label": "Higher-risk merchant category", "value": f["category"],
                  "evidence": f"Category '{f['category'].replace('_', ' ')}' is considered higher risk and the customer does not usually use it."})
    if f["night_rare"]:
        s.append({"key": "odd_timing", "label": "Unusual transaction time", "value": f["hour"],
                  "evidence": f"Made at {f['hour']:02d}:00 local time; only {f['night_fraction']*100:.1f}% of this customer's history is overnight."})
    if f["new_category"]:
        s.append({"key": "new_category", "label": "New spending category", "value": f["category"],
                  "evidence": f"Customer has never spent in '{f['category'].replace('_', ' ')}' before."})
    return s


# ------------------------------------------------------------------ weights ("Risk Assessment")
def _tier(x: float, tiers: list[tuple[float, float]]) -> float:
    pts = 0.0
    for threshold, p in tiers:
        if x >= threshold:
            pts = p
    return pts


WEIGHT_TABLE = {
    "amount_deviation": "ratio tiers: >=2x:6, >=3x:14, >=5x:22, >=10x:30 (x0.6 if z<2 or cold start)",
    "burst": ">=2 prior in 10m:10, >=4:20, >=6:24; or >=6 in 1h:8",
    "new_beneficiary": "10 (x0.6 cold start)",
    "large_new_beneficiary": "ratio>=3x:12, >=6x:16",
    "international": "14 (5 if the customer already has activity in that country)",
    "unusual_location": "6",
    "failed_attempts": ">=2:8, >=3:14, >=4:18",
    "risky_merchant": "8",
    "odd_timing": "8",
    "new_category": "3",
    "ml_anomaly": f"{ML_WEIGHT} x Isolation Forest score (0-100)",
}


def weigh_signals(signals: list[dict[str, Any]], f: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert detected signals into point contributions."""
    cold = 0.6 if f["cold_start"] else 1.0
    factors = []
    for sig in signals:
        k = sig["key"]
        if k == "amount_deviation":
            pts = _tier(f["ratio"], [(2, 6), (3, 14), (5, 22), (10, 30)]) * (1.0 if f["z"] >= 2.0 else 0.6) * cold
        elif k == "burst":
            n = f["burst_10m"]
            pts = 24 if n >= 6 else 20 if n >= 4 else 10 if n >= 2 else 8
        elif k == "new_beneficiary":
            pts = 10 * cold
        elif k == "large_new_beneficiary":
            pts = _tier(f["ratio"], [(3, 12), (6, 16)]) * cold
        elif k == "international":
            pts = 5 if f["country_seen"] else 14
        elif k == "unusual_location":
            pts = 6
        elif k == "failed_attempts":
            pts = _tier(f["failed_24h"], [(2, 8), (3, 14), (4, 18)])
        elif k in ("risky_merchant", "odd_timing"):
            pts = 8
        elif k == "new_category":
            pts = 3
        else:  # pragma: no cover
            pts = 0
        if pts > 0:
            factors.append({**sig, "points": round(pts, 1)})
    return factors


def rules_total(f: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    factors = weigh_signals(detect_signals(f), f)
    return sum(x["points"] for x in factors), factors


# ------------------------------------------------------------------ ML component
class RiskModel:
    """Isolation Forest + percentile calibration fitted on the training window only."""

    def __init__(self, n_estimators: int = 150, random_state: int = 42):
        self.model = IsolationForest(n_estimators=n_estimators, contamination="auto", random_state=random_state, n_jobs=1)
        self.p50 = 0.0
        self.p99 = 1.0
        self.fitted = False
        self.n_train = 0
        self.feature_names = ML_FEATURE_NAMES
        self.trained_until: str | None = None

    def fit(self, vectors: list[list[float]], trained_until: str | None = None) -> "RiskModel":
        X = np.asarray(vectors, dtype=float)
        self.model.fit(X)
        raw = -self.model.score_samples(X)
        self.p50, self.p99 = float(np.percentile(raw, 50)), float(np.percentile(raw, 99))
        if self.p99 - self.p50 < 1e-9:
            self.p99 = self.p50 + 1e-9
        self.fitted = True
        self.n_train = len(X)
        self.trained_until = trained_until
        return self

    def raw_scores(self, vectors: list[list[float]]) -> np.ndarray:
        return -self.model.score_samples(np.asarray(vectors, dtype=float))

    def calibrate(self, raw: np.ndarray) -> np.ndarray:
        return np.clip((raw - self.p50) / (self.p99 - self.p50), 0.0, 1.0) * 100.0

    def ml_scores(self, vectors: list[list[float]]) -> list[float]:
        if not vectors:
            return []
        return [float(x) for x in self.calibrate(self.raw_scores(vectors))]

    def save(self, path: Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> "RiskModel | None":
        try:
            m = joblib.load(path)
            return m if isinstance(m, RiskModel) and m.fitted else None
        except Exception:
            return None


def combine(f: dict[str, Any], ml_score: float) -> dict[str, Any]:
    """Full hybrid scoring from features + calibrated ML score."""
    rule_pts, factors = rules_total(f)
    ml_pts = round(ML_WEIGHT * ml_score, 1)
    if ml_pts >= 1.0:
        factors.append({"key": "ml_anomaly", "label": "Statistical anomaly (Isolation Forest)", "value": round(ml_score, 1),
                        "points": ml_pts,
                        "evidence": f"The combination of features is unusual versus the training window (anomaly score {ml_score:.0f}/100)."})
    total = min(100.0, rule_pts + (ml_pts if ml_pts >= 1.0 else 0.0))
    total = round(total, 1)
    factors.sort(key=lambda x: -x["points"])
    return {"score": total, "level": risk_level(total), "rule_points": round(rule_pts, 1), "ml_score": round(ml_score, 1),
            "ml_points": ml_pts if ml_pts >= 1.0 else 0.0, "factors": factors}


# ------------------------------------------------------------------ counterfactuals
_NEUTRALISE: dict[str, tuple[str, dict[str, Any]]] = {
    "amount_deviation": ("If the amount were in line with the customer's typical spending", {"__amount__": True}),
    "burst": ("If there had been no burst of recent transactions", {"burst_10m": 0, "burst_1h": 0}),
    "new_beneficiary": ("If the beneficiary were already known to the customer", {"new_beneficiary": 0}),
    "large_new_beneficiary": ("If the beneficiary were already known to the customer", {"new_beneficiary": 0}),
    "international": ("If the transaction were made in the customer's home country", {"international": 0}),
    "unusual_location": ("If the location were one the customer already uses", {"new_city": 0}),
    "failed_attempts": ("If there were no repeated failed attempts", {"failed_24h": 0}),
    "risky_merchant": ("If the merchant were not in a higher-risk category", {"risky_category": 0}),
    "odd_timing": ("If the payment were made during the customer's usual hours", {"night_rare": 0}),
    "new_category": ("If the spending category were familiar", {"new_category": 0}),
}


def _rescore(f: dict[str, Any], overrides: dict[str, Any], ml_pts: float) -> float:
    g = dict(f)
    if overrides.pop("__amount__", False):
        g["ratio"], g["z"] = 1.0, 0.0
    g.update(overrides)
    rule_pts, _ = rules_total(g)
    return min(100.0, rule_pts + ml_pts)


def counterfactuals(f: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Single-change counterfactuals. The ML component is held constant (documented limitation)."""
    base = result["score"]
    ml_pts = result["ml_points"]
    seen: dict[str, dict[str, Any]] = {}
    for fac in result["factors"]:
        if fac["key"] not in _NEUTRALISE:
            continue
        text, ov = _NEUTRALISE[fac["key"]]
        new = round(_rescore(f, dict(ov), ml_pts), 1)
        if text in seen and seen[text]["new_score"] <= new:
            continue
        seen[text] = {"change": text, "new_score": new, "new_level": risk_level(new), "delta": round(new - base, 1)}
    items = sorted(seen.values(), key=lambda x: x["delta"])
    out: dict[str, Any] = {"changes": items[:5], "amount_limits": None}

    if f["is_debit"] and f["baseline_mean"] > 0:
        mean, std = f["baseline_mean"], f["baseline_std"]

        def score_at(amount: float) -> float:
            g = dict(f)
            af = amount_features(amount, mean, std, f["baseline_n"])
            g["ratio"], g["z"] = af["ratio"], af["z"]
            return _rescore(g, {}, ml_pts)

        def max_amount(limit: float) -> float | None:
            if score_at(0.01) >= limit:
                return None
            lo, hi = 0.01, max(f["amount"], mean) * 2
            for _ in range(40):
                mid = (lo + hi) / 2
                if score_at(mid) < limit:
                    lo = mid
                else:
                    hi = mid
            return round(lo, 2)

        out["amount_limits"] = {"below_medium": max_amount(LOW_MAX), "below_high": max_amount(HIGH_MIN)}
    return out
