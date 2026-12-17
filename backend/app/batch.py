"""Batch helpers shared by the seeder, the CSV uploader and the evaluation script."""
from __future__ import annotations

from typing import Any

from .features import Profile, compute_features, to_vector
from .scoring import RiskModel, combine


def featurize(customers: list[dict[str, Any]], txns: list[dict[str, Any]],
              profiles: dict[str, Profile] | None = None) -> tuple[list[dict[str, Any]], dict[str, Profile]]:
    """Chronological pass: features use only strictly-earlier history of the same customer.

    `txns` must be sorted by timestamp. Returns (features aligned with txns, final profiles).
    """
    cmap = {c["id"]: c for c in customers}
    profiles = profiles if profiles is not None else {}
    out: list[dict[str, Any]] = []
    for t in txns:
        cid = t["customer_id"]
        p = profiles.get(cid)
        if p is None:
            c = cmap.get(cid, {})
            p = profiles[cid] = Profile(c.get("home_city", t["location"]), c.get("home_country", t["country"]))
        out.append(compute_features(t, p))
        p.update(t)
    return out, profiles


def fit_model(features: list[dict[str, Any]], n_train: int, trained_until: str | None = None) -> RiskModel:
    """Fit the unsupervised Isolation Forest on the first `n_train` rows only (training window)."""
    return RiskModel().fit([to_vector(f) for f in features[:n_train]], trained_until)


def score_all(features: list[dict[str, Any]], model: RiskModel) -> list[dict[str, Any]]:
    ml = model.ml_scores([to_vector(f) for f in features])
    return [combine(f, m) for f, m in zip(features, ml)]
