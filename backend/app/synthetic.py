"""Reproducible SYNTHETIC financial transaction generator.

All people, merchants and beneficiaries are fictional. No real financial data is used.
The generator is fully deterministic for a given (seed, anchor) pair.

It produces three kinds of records:
  * ordinary behaviour per customer profile,
  * *hard negatives*: legitimate but unusual behaviour (big purchase, holiday abroad, ...),
  * injected anomalies with a ground-truth label (`is_anomaly`, `anomaly_type`). A share of the
    injected anomalies is deliberately subtle, so detection is not trivially perfect.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta
from typing import Any

FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Zara", "Ethan", "Lena", "Omar", "Priya", "Lucas",
         "Nina", "Kenji", "Amara", "Mateo", "Ivy", "Rohan", "Clara", "Yusuf", "Elena", "Hugo", "Anika",
         "Felix", "Mei", "Diego", "Sana", "Theo", "Rhea", "Jonas", "Leila"]
LAST = ["Sharma", "Okafor", "Novak", "Bianchi", "Haddad", "Lindqvist", "Moreau", "Tanaka", "Reyes",
        "Kapoor", "Fischer", "Costa", "Ahmed", "Petrov", "Walsh", "Mensah", "Silva", "Kim", "Rossi", "Dubois"]

# (home country -> cities). Currency is nominal USD everywhere for simplicity.
GEO: dict[str, list[str]] = {
    "United States": ["Austin", "Denver", "Seattle", "Chicago", "Boston"],
    "United Kingdom": ["Leeds", "Bristol", "Glasgow", "Cardiff"],
    "India": ["Pune", "Jaipur", "Kochi", "Indore", "Nagpur"],
    "United Arab Emirates": ["Abu Dhabi", "Dubai", "Sharjah"],
    "Germany": ["Hamburg", "Leipzig", "Stuttgart"],
}
FOREIGN_POOL = [("Lagos", "Nigeria"), ("Bucharest", "Romania"), ("Manila", "Philippines"),
                ("Kyiv", "Ukraine"), ("Panama City", "Panama"), ("Jakarta", "Indonesia"),
                ("Tallinn", "Estonia"), ("Nicosia", "Cyprus")]
HOLIDAY_POOL = [("Lisbon", "Portugal"), ("Bangkok", "Thailand"), ("Singapore", "Singapore"),
                ("Barcelona", "Spain"), ("Istanbul", "Turkey")]

# category -> (merchants, lognormal mean $, sigma, txn_type, weight)
CATS: dict[str, tuple[list[str], float, float, str, float]] = {
    "groceries": (["FreshNest Market", "GreenBasket", "DailyHarvest", "Corner Pantry"], 55, 0.45, "purchase", 22),
    "restaurants": (["Saffron Table", "Noodle Loft", "Brick Oven Co", "Cafe Meridian"], 32, 0.5, "purchase", 16),
    "transport": (["CityRide", "MetroPass", "QuickCab"], 18, 0.5, "purchase", 12),
    "fuel": (["PetroPoint", "StationOne"], 52, 0.3, "purchase", 6),
    "shopping": (["UrbanThread", "HomeNook", "BookBarn", "PixelShop"], 80, 0.7, "purchase", 12),
    "entertainment": (["CineHouse", "StreamBox", "GameVault"], 28, 0.5, "purchase", 7),
    "healthcare": (["WellCare Pharmacy", "CityClinic"], 70, 0.6, "purchase", 4),
    "subscriptions": (["CloudNotes", "FitPass", "NewsDaily"], 14, 0.3, "bill_payment", 5),
    "utilities": (["PowerGrid Utility", "AquaServe", "NetFiber"], 110, 0.35, "bill_payment", 4),
    "cash_withdrawal": (["ATM Network"], 90, 0.45, "withdrawal", 5),
    "travel": (["SkyJet Airways", "StayWell Hotels"], 320, 0.6, "purchase", 1.5),
}
HIGH_RISK_CATS = {
    "crypto_exchange": ["CoinHarbor", "BitLedger"],
    "gambling": ["LuckyStreak Casino", "BetNova"],
    "money_transfer": ["QuickWire Remit", "GlobalSend"],
    "gift_cards": ["GiftVault", "CardCorner"],
}
LUXURY = {"electronics": ["TechHaven", "GadgetPlanet"], "jewelry": ["Aurelia Jewellers", "GemLine"]}
PAYMENT_METHODS = ["card", "card", "card", "upi_wallet", "bank_transfer"]
SEGMENTS = {
    "student": 0.55, "young_professional": 1.0, "family": 1.6, "small_business": 2.2, "high_net_worth": 3.4,
}


def _lognorm(rng: random.Random, mean: float, sigma: float) -> float:
    mu = math.log(mean) - sigma**2 / 2
    return max(1.0, rng.lognormvariate(mu, sigma))


def _pick_weighted(rng: random.Random, items: list[tuple[Any, float]]) -> Any:
    total = sum(w for _, w in items)
    r = rng.uniform(0, total)
    acc = 0.0
    for item, w in items:
        acc += w
        if r <= acc:
            return item
    return items[-1][0]


def generate_dataset(
    seed: int = 42,
    anchor: datetime | None = None,
    n_customers: int = 120,
    n_days: int = 90,
    anomaly_rate: float = 0.045,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (customers, transactions) sorted chronologically with sequential IDs."""
    rng = random.Random(seed)
    anchor = anchor or datetime(2026, 1, 31, 23, 59)
    start = anchor - timedelta(days=n_days)

    # ---------------- customers ----------------
    customers: list[dict[str, Any]] = []
    profiles: dict[str, dict[str, Any]] = {}
    ben_counter = 1000
    for i in range(1, n_customers + 1):
        cid = f"CUST-{i:04d}"
        country = rng.choice(list(GEO))
        city = rng.choice(GEO[country])
        segment = _pick_weighted(rng, [("student", 1), ("young_professional", 4), ("family", 3),
                                       ("small_business", 1.5), ("high_net_worth", 0.8)])
        scale = SEGMENTS[segment] * rng.uniform(0.8, 1.25)
        cats = rng.sample(list(CATS), k=rng.randint(6, 9))
        merchants = {c: rng.sample(CATS[c][0], k=min(len(CATS[c][0]), rng.randint(1, 3))) for c in cats}
        bens = []
        for _ in range(rng.randint(2, 4)):
            ben_counter += 1
            bens.append(f"BEN-{ben_counter}")
        active_start = rng.choice([7, 8, 9, 10])
        active_end = rng.choice([20, 21, 22, 23])
        profiles[cid] = {
            "scale": scale, "cats": cats, "merchants": merchants, "bens": bens, "country": country,
            "city": city, "rate": rng.uniform(0.4, 0.85), "salary": rng.random() < 0.7,
            "salary_day": rng.choice([1, 15, 25, 28]), "segment": segment,
            "active": (active_start, active_end), "cities": [city] + rng.sample(GEO[country], k=min(2, len(GEO[country]))),
            "pm": rng.choice(PAYMENT_METHODS),
        }
        customers.append({
            "id": cid, "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "segment": segment,
            "home_city": city, "home_country": country,
        })

    txns: list[dict[str, Any]] = []

    def add(cid, ts, amount, merchant, cat, city, country, pm, ben, ttype, status="success",
            anomaly=False, atype=None):
        txns.append({
            "customer_id": cid, "timestamp": ts, "amount": round(float(amount), 2), "currency": "USD",
            "merchant": merchant, "merchant_category": cat, "location": city, "country": country,
            "payment_method": pm, "beneficiary": ben, "transaction_type": ttype, "status": status,
            "is_anomaly": anomaly, "anomaly_type": atype,
        })

    def rand_time(day: datetime, p: dict[str, Any]) -> datetime:
        lo, hi = p["active"]
        hour = min(23, max(0, int(rng.triangular(lo, hi + 0.99, (lo + hi) / 2))))
        return day.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59), microsecond=0)

    # ---------------- ordinary behaviour (+ hard negatives) ----------------
    for cid, p in profiles.items():
        cat_w = [(c, CATS[c][4]) for c in p["cats"]]
        away_until = None
        away_place = None
        for d in range(n_days + 1):  # +1 so the final (partial) day up to the anchor is included
            day = (start + timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0)
            # holiday abroad block (legitimate; hard negative)
            if away_until is None and rng.random() < 0.004:
                away_until = day + timedelta(days=rng.randint(3, 6))
                away_place = rng.choice(HOLIDAY_POOL)
            if away_until and day > away_until:
                away_until = away_place = None
            city, country = (away_place if away_until else (rng.choice(p["cities"]), p["country"]))
            if p["salary"] and day.day == p["salary_day"]:
                add(cid, day.replace(hour=rng.randint(6, 9), minute=rng.randint(0, 59)),
                    _lognorm(rng, 2200 * p["scale"], 0.12), "Employer Payroll Ltd", "salary",
                    p["city"], p["country"], "bank_transfer", None, "salary")
            if day.day == 3 and p["bens"]:  # monthly rent-like transfer
                add(cid, rand_time(day, p), _lognorm(rng, 650 * p["scale"], 0.1), "Bank Transfer", "transfer",
                    p["city"], p["country"], "bank_transfer", p["bens"][0], "transfer")
            n = 0
            lam = p["rate"] * (1.15 if day.weekday() >= 5 else 1.0)
            while rng.random() < lam / (1 + lam) and n < 5:
                n += 1
            for _ in range(n):
                c = _pick_weighted(rng, cat_w)
                merchants, mean, sigma, ttype, _w = CATS[c]
                m = rng.choice(p["merchants"].get(c, merchants))
                amount = _lognorm(rng, mean * p["scale"] ** 0.8, sigma)
                add(cid, rand_time(day, p), amount, m, c, city, country, p["pm"], None, ttype)
            # occasional ordinary p2p transfer to a known beneficiary
            if rng.random() < 0.06 * p["scale"] ** 0.3:
                add(cid, rand_time(day, p), _lognorm(rng, 180 * p["scale"], 0.5), "Bank Transfer", "transfer",
                    p["city"], p["country"], "bank_transfer", rng.choice(p["bens"]), "transfer")
            # --- hard negatives (label = normal) ---
            r = rng.random()
            if r < 0.012:  # legit big purchase
                m = rng.choice(LUXURY["electronics"])
                add(cid, rand_time(day, p), _lognorm(rng, 550 * p["scale"], 0.35), m, "electronics",
                    p["city"], p["country"], p["pm"], None, "purchase")
            elif r < 0.019:  # first-time legitimate small transfer to a new beneficiary
                ben_counter += 1
                p["bens"].append(f"BEN-{ben_counter}")
                add(cid, rand_time(day, p), _lognorm(rng, 90 * p["scale"], 0.5), "Bank Transfer", "transfer",
                    p["city"], p["country"], "bank_transfer", p["bens"][-1], "transfer")
            elif r < 0.024:  # late evening purchase
                add(cid, day.replace(hour=rng.choice([23, 0, 1]), minute=rng.randint(0, 59)),
                    _lognorm(rng, 35 * p["scale"], 0.5), rng.choice(CATS["entertainment"][0]), "entertainment",
                    city, country, p["pm"], None, "purchase")

    n_normal = len(txns)

    # ---------------- injected anomalies ----------------
    target = int(n_normal * anomaly_rate)
    cust_ids = list(profiles)
    kinds = [("large_transfer", 3.5), ("rapid_burst", 1.0), ("new_beneficiary_large", 3.5),
             ("international_unusual", 3.0), ("late_night", 2.5), ("account_takeover", 1.2)]
    injected = 0
    while injected < target:
        kind = _pick_weighted(rng, kinds)
        cid = rng.choice(cust_ids)
        p = profiles[cid]
        subtle = rng.random() < 0.30
        # keep a 14-day warm-up so every customer has history
        day = start + timedelta(days=rng.randint(14, n_days))
        base = _lognorm(rng, 150 * p["scale"], 0.2)  # reference "typical" ticket for scaling
        hour = rng.randint(9, 21)
        ts = day.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59), microsecond=0)
        if ts > anchor:
            continue
        pcity, pcountry = p["city"], p["country"]
        if kind == "large_transfer":
            mult = rng.uniform(2.8, 4.5) if subtle else rng.uniform(7, 22)
            add(cid, ts, base * mult, "Bank Transfer", "transfer", pcity, pcountry, "bank_transfer",
                rng.choice(p["bens"]), "transfer", anomaly=True, atype=kind)
            injected += 1
        elif kind == "new_beneficiary_large":
            ben_counter += 1
            mult = rng.uniform(2.5, 4.0) if subtle else rng.uniform(5, 16)
            add(cid, ts, base * mult, "Bank Transfer", "transfer", pcity, pcountry, "bank_transfer",
                f"BEN-{ben_counter}", "transfer", anomaly=True, atype=kind)
            injected += 1
        elif kind == "rapid_burst":
            k = rng.randint(3, 4) if subtle else rng.randint(5, 9)
            cat = rng.choice(list(HIGH_RISK_CATS) + ["shopping", "electronics"])
            merch = rng.choice(HIGH_RISK_CATS.get(cat) or LUXURY.get(cat) or CATS["shopping"][0])
            t = ts
            for _ in range(k):
                add(cid, t, base * rng.uniform(0.6, 1.5 if subtle else 2.5), merch, cat, pcity, pcountry, "card",
                    None, "purchase", anomaly=True, atype=kind)
                t += timedelta(seconds=rng.randint(25, 110))
                injected += 1
        elif kind == "international_unusual":
            city, country = rng.choice(FOREIGN_POOL)
            cat = rng.choice(list(HIGH_RISK_CATS) + ["electronics", "jewelry"])
            merch = rng.choice(HIGH_RISK_CATS.get(cat) or LUXURY.get(cat))
            mult = rng.uniform(1.8, 3.0) if subtle else rng.uniform(3, 9)
            add(cid, ts, base * mult, merch, cat, city, country, "card", None, "purchase",
                anomaly=True, atype=kind)
            injected += 1
        elif kind == "late_night":
            cat = rng.choice(["gambling", "crypto_exchange", "shopping", "gift_cards"])
            merch = rng.choice(HIGH_RISK_CATS.get(cat) or CATS["shopping"][0])
            mult = rng.uniform(1.5, 3.0) if subtle else rng.uniform(3, 10)
            nts = day.replace(hour=rng.randint(1, 4), minute=rng.randint(0, 59), second=rng.randint(0, 59))
            add(cid, nts, base * mult, merch, cat, pcity, pcountry, "card", None, "purchase",
                anomaly=True, atype=kind)
            injected += 1
        elif kind == "account_takeover":
            ben_counter += 1
            t = day.replace(hour=rng.randint(1, 4), minute=rng.randint(0, 40), second=rng.randint(0, 59))
            tries = rng.randint(2, 3) if subtle else rng.randint(3, 4)
            city, country = (pcity, pcountry) if subtle else rng.choice(FOREIGN_POOL)
            for _ in range(tries):
                add(cid, t, base * rng.uniform(0.5, 2.0), "Bank Transfer", "transfer", city, country,
                    "bank_transfer", f"BEN-{ben_counter}", "transfer", status="failed", anomaly=True, atype=kind)
                t += timedelta(seconds=rng.randint(40, 200))
                injected += 1
            add(cid, t, base * (rng.uniform(3, 5) if subtle else rng.uniform(8, 20)), "Bank Transfer", "transfer",
                city, country, "bank_transfer", f"BEN-{ben_counter}", "transfer", anomaly=True, atype=kind)
            injected += 1

    txns = [t for t in txns if t["timestamp"] <= anchor]
    txns.sort(key=lambda t: (t["timestamp"], t["customer_id"]))
    for i, t in enumerate(txns, 1):
        t["id"] = f"TXN-{i:06d}"
    return customers, txns
