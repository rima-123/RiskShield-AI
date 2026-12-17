"""Behavioural profile accumulator and per-transaction feature extraction.

Features for a transaction are computed ONLY from that customer's history that happened strictly
before the transaction (no look-ahead), so batch scoring and live scoring behave identically.
Protected personal characteristics (name, segment, gender, ...) are never used as features.
"""
from __future__ import annotations

import math
from collections import Counter, deque
from datetime import datetime, timedelta
from typing import Any

DEBIT_TYPES = {"purchase", "transfer", "bill_payment", "withdrawal"}
RISKY_CATEGORIES = {"crypto_exchange", "gambling", "money_transfer", "gift_cards"}
GLOBAL_FALLBACK_MEAN = 80.0
# Neutral per-type baselines used only until a customer has >= 3 observations (cold start).
FALLBACK_MEAN = {"purchase": 80.0, "transfer": 400.0, "bill_payment": 110.0, "withdrawal": 100.0}
MIN_HISTORY = 5  # below this a customer is "cold start" and deviation signals are down-weighted
NIGHT_HOURS = (0, 1, 2, 3, 4)


class Profile:
    """Running behavioural baseline for one customer (Welford statistics + sets/counters)."""

    def __init__(self, home_city: str, home_country: str):
        self.home_city = home_city
        self.home_country = home_country
        self.stats: dict[str, list[float]] = {}  # type -> [n, mean, m2]
        self.all_stats: list[float] = [0, 0.0, 0.0]
        self.cities: Counter[str] = Counter([home_city])
        self.countries: Counter[str] = Counter()
        self.beneficiaries: set[str] = set()
        self.merchants: set[str] = set()
        self.categories: Counter[str] = Counter()
        self.hours: list[int] = [0] * 24
        self.recent: deque[tuple[datetime, str]] = deque(maxlen=400)
        self.last_ts: datetime | None = None

    @staticmethod
    def _welford(s: list[float], x: float) -> None:
        s[0] += 1
        d = x - s[1]
        s[1] += d / s[0]
        s[2] += d * (x - s[1])

    @property
    def n_debit(self) -> int:
        return int(self.all_stats[0])

    def baseline(self, ttype: str) -> tuple[float, float, int]:
        """(mean, std, n) for the transaction type if enough data, else the overall debit baseline."""
        s = self.stats.get(ttype)
        if s and s[0] >= 3:
            n, mean, m2 = s
        else:
            n, mean, m2 = self.all_stats
        if n >= 3:
            std = math.sqrt(m2 / (n - 1)) if n > 1 else 0.0
            return mean, std, int(n)
        fb = FALLBACK_MEAN.get(ttype, GLOBAL_FALLBACK_MEAN)
        return fb, fb * 0.5, int(n)

    def night_fraction(self) -> float:
        n = sum(self.hours)
        return sum(self.hours[h] for h in NIGHT_HOURS) / n if n else 0.0

    def update(self, t: dict[str, Any]) -> None:
        ts: datetime = t["timestamp"]
        self.recent.append((ts, t.get("status", "success")))
        if self.last_ts is None or ts > self.last_ts:
            self.last_ts = ts
        if t.get("status") == "failed" or t["transaction_type"] not in DEBIT_TYPES:
            return  # failed attempts and credits do not shape "normal spending"
        amt = float(t["amount"])
        self._welford(self.all_stats, amt)
        self._welford(self.stats.setdefault(t["transaction_type"], [0, 0.0, 0.0]), amt)
        self.cities[t["location"]] += 1
        self.countries[t["country"]] += 1
        if t.get("beneficiary"):
            self.beneficiaries.add(t["beneficiary"])
        self.merchants.add(t["merchant"])
        self.categories[t["merchant_category"]] += 1
        self.hours[ts.hour] += 1


def amount_features(amount: float, mean: float, std: float, n: int) -> dict[str, float]:
    std_floor = max(std, 0.35 * mean, 5.0)
    return {"ratio": amount / max(mean, 1.0), "z": (amount - mean) / std_floor}


def compute_features(txn: dict[str, Any], prof: Profile, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Derive behavioural features. `extra` lets the what-if lab inject simulated context
    (e.g. {"burst_10m": 4, "failed_24h": 2})."""
    extra = extra or {}
    ts: datetime = txn["timestamp"]
    ttype = txn["transaction_type"]
    is_debit = ttype in DEBIT_TYPES
    failed = txn.get("status") == "failed"
    mean, std, n_base = prof.baseline(ttype)
    amt = float(txn["amount"])
    af = amount_features(amt, mean, std, n_base) if is_debit else {"ratio": 0.0, "z": 0.0}

    burst_10m = burst_1h = failed_prior = 0
    for t, st in reversed(prof.recent):
        if t > ts:
            continue
        age = ts - t
        if age > timedelta(hours=24):
            break
        if age <= timedelta(hours=1):
            burst_1h += 1
            if age <= timedelta(minutes=10):
                burst_10m += 1
        if st == "failed":
            failed_prior += 1
    failed_24h = failed_prior + (1 if failed else 0)

    ben = txn.get("beneficiary")
    new_beneficiary = int(ttype == "transfer" and bool(ben) and ben not in prof.beneficiaries)
    country = txn["country"]
    international = int(country != prof.home_country)
    country_seen = int(prof.countries[country] > 0)
    new_city = int((not international) and txn["location"] not in prof.cities)
    cat = txn["merchant_category"]
    risky = int(cat in RISKY_CATEGORIES and prof.categories[cat] < 3)
    new_category = int(prof.n_debit >= 10 and prof.categories[cat] == 0 and cat not in RISKY_CATEGORIES
                       and is_debit and cat not in ("transfer",))
    hour = ts.hour
    night_frac = prof.night_fraction()
    night_rare = int(is_debit and hour in NIGHT_HOURS and night_frac < 0.04)
    mins_since = ((ts - prof.last_ts).total_seconds() / 60.0) if prof.last_ts and prof.last_ts <= ts else 1e4

    f: dict[str, Any] = {
        "amount": amt, "is_debit": int(is_debit), "failed": int(failed),
        "baseline_mean": mean, "baseline_std": std, "baseline_n": n_base,
        "ratio": af["ratio"], "z": af["z"],
        "cold_start": int(prof.n_debit < MIN_HISTORY),
        "burst_10m": burst_10m, "burst_1h": burst_1h, "failed_24h": failed_24h,
        "new_beneficiary": new_beneficiary, "international": international, "country_seen": country_seen,
        "new_city": new_city, "risky_category": risky, "new_category": new_category,
        "night_rare": night_rare, "hour": hour, "night_fraction": night_frac,
        "mins_since_last": mins_since, "category": cat, "country": country, "city": txn["location"],
        "beneficiary": ben, "transaction_type": ttype,
    }
    f.update({k: v for k, v in extra.items() if k in f or k in ("burst_10m", "burst_1h", "failed_24h")})
    return f


ML_FEATURE_NAMES = [
    "log_amount", "z_clipped", "ratio_clipped", "burst_10m", "burst_1h", "failed_24h", "new_beneficiary",
    "new_city", "international_unseen", "risky_category", "night_rare", "hour_sin", "hour_cos",
    "new_category", "log_mins_since_last",
]


def to_vector(f: dict[str, Any]) -> list[float]:
    h = f["hour"]
    return [
        math.log1p(f["amount"]),
        max(-5.0, min(15.0, f["z"])),
        min(30.0, f["ratio"]),
        float(min(f["burst_10m"], 10)),
        float(min(f["burst_1h"], 20)),
        float(min(f["failed_24h"], 6)),
        float(f["new_beneficiary"]),
        float(f["new_city"]),
        float(f["international"] and not f["country_seen"]),
        float(f["risky_category"]),
        float(f["night_rare"]),
        math.sin(2 * math.pi * h / 24),
        math.cos(2 * math.pi * h / 24),
        float(f["new_category"]),
        math.log1p(min(f["mins_since_last"], 60 * 24 * 7)),
    ]
