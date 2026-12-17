"""Live transaction simulator scenarios and the Risk Scenario Lab (what-if) engine."""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents import Orchestrator
from .db import Customer, Transaction, utcnow
from .schemas import WhatIfParams
from .services import analyze_and_store, ensure_model, load_profile
from .synthetic import GEO

SCENARIOS: list[dict[str, Any]] = [
    {"id": "normal_grocery", "name": "Normal grocery purchase", "icon": "shopping-cart", "transactions": 1,
     "description": "A routine grocery purchase at a familiar merchant, in the customer's home city.", "expected": "low"},
    {"id": "regular_salary", "name": "Regular salary payment", "icon": "banknote", "transactions": 1,
     "description": "An incoming monthly payroll credit matching the customer's usual amount.", "expected": "low"},
    {"id": "unusual_large_transfer", "name": "Unusually large transfer", "icon": "arrow-up-right", "transactions": 1,
     "description": "A transfer to a known beneficiary roughly twelve times the customer's usual amount.", "expected": "medium"},
    {"id": "rapid_transactions", "name": "Multiple rapid transactions", "icon": "zap", "transactions": 6,
     "description": "Six gift-card purchases within five minutes, a typical card-testing / cash-out pattern.", "expected": "medium"},
    {"id": "new_beneficiary_large", "name": "New beneficiary, large transfer", "icon": "user-plus", "transactions": 1,
     "description": "A first-time beneficiary receives a transfer several times larger than usual.", "expected": "medium"},
    {"id": "unusual_international", "name": "Unusual international transaction", "icon": "globe", "transactions": 1,
     "description": "A high-value crypto-exchange purchase in a country the customer has never used.", "expected": "medium"},
    {"id": "late_night", "name": "Suspicious late-night payment", "icon": "moon", "transactions": 1,
     "description": "A large online gambling payment at about 02:40 from a customer who never transacts overnight.", "expected": "medium"},
    {"id": "account_takeover", "name": "Possible account takeover", "icon": "shield-alert", "transactions": 4,
     "description": "Three failed transfers to a new payee from abroad at night, then a very large successful transfer.", "expected": "high"},
    {"id": "custom", "name": "Custom transaction", "icon": "sliders", "transactions": 1,
     "description": "Build your own transaction using the fields below.", "expected": "varies"},
]

LAB_MERCHANTS = {"groceries": "FreshNest Market", "restaurants": "Saffron Table", "shopping": "UrbanThread", "electronics": "TechHaven",
                 "jewelry": "Aurelia Jewellers", "crypto_exchange": "CoinHarbor", "gambling": "LuckyStreak Casino",
                 "gift_cards": "GiftVault", "money_transfer": "QuickWire Remit", "travel": "SkyJet Airways",
                 "utilities": "PowerGrid Utility", "transport": "CityRide", "cash_withdrawal": "ATM Network"}


def scenario_list() -> list[dict[str, Any]]:
    return SCENARIOS


def _eligible_customers(db: Session) -> list[Customer]:
    rows = db.execute(select(Transaction.customer_id, func.count()).where(Transaction.status == "success")
                      .group_by(Transaction.customer_id).having(func.count() >= 30).order_by(Transaction.customer_id)).all()
    ids = [r[0] for r in rows]
    if not ids:
        return list(db.execute(select(Customer).order_by(Customer.id).limit(50)).scalars())
    return list(db.execute(select(Customer).where(Customer.id.in_(ids)).order_by(Customer.id)).scalars())


def pick_customer(db: Session, scenario_id: str, customer_id: str | None) -> Customer:
    if customer_id:
        c = db.get(Customer, customer_id)
        if c is None:
            raise KeyError(customer_id)
        return c
    pool = _eligible_customers(db)
    if not pool:
        raise KeyError("no customers available")
    h = int(hashlib.sha256(scenario_id.encode()).hexdigest(), 16)
    return pool[h % len(pool)]


def _recent_past(hour: int, minute: int, now: datetime) -> datetime:
    t = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return t if t <= now else t - timedelta(days=1)


def _daytime(now: datetime) -> datetime:
    return now if 8 <= now.hour <= 20 else _recent_past(13, 10, now)


def _top_value(db: Session, col, customer_id: str, where=None) -> str | None:
    q = select(col, func.count()).where(Transaction.customer_id == customer_id)
    if where is not None:
        q = q.where(where)
    row = db.execute(q.group_by(col).order_by(func.count().desc(), col).limit(1)).first()
    return row[0] if row else None


def build_scenario(db: Session, scenario_id: str, c: Customer, o: dict[str, Any]) -> list[dict[str, Any]]:
    prof = load_profile(db, c)
    p_mean = prof.baseline("purchase")[0]
    t_mean = prof.baseline("transfer")[0]
    now = utcnow().replace(microsecond=0)
    base = {"customer_id": c.id, "currency": "USD", "location": c.home_city, "country": c.home_country, "payment_method": "card",
            "beneficiary": None, "status": "success"}
    known_ben = _top_value(db, Transaction.beneficiary, c.id, Transaction.beneficiary.is_not(None)) or "BEN-1001"
    new_ben = "BEN-9" + hashlib.sha256((c.id + scenario_id).encode()).hexdigest()[:3].upper()
    out: list[dict[str, Any]] = []
    sid = scenario_id
    if sid == "normal_grocery":
        m = _top_value(db, Transaction.merchant, c.id, Transaction.merchant_category == "groceries") or "FreshNest Market"
        out = [{**base, "timestamp": _daytime(now), "amount": round(max(8.0, p_mean * 0.8), 2), "merchant": m,
                "merchant_category": "groceries", "transaction_type": "purchase"}]
    elif sid == "regular_salary":
        amt = db.execute(select(func.avg(Transaction.amount)).where(Transaction.customer_id == c.id, Transaction.transaction_type == "salary")).scalar()
        out = [{**base, "timestamp": _daytime(now), "amount": round(float(amt or 2200), 2), "merchant": "Employer Payroll Ltd",
                "merchant_category": "salary", "transaction_type": "salary", "payment_method": "bank_transfer"}]
    elif sid == "unusual_large_transfer":
        out = [{**base, "timestamp": _daytime(now), "amount": round(max(12 * t_mean, 3500.0), 2), "merchant": "Bank Transfer",
                "merchant_category": "transfer", "transaction_type": "transfer", "payment_method": "bank_transfer", "beneficiary": known_ben}]
    elif sid == "rapid_transactions":
        amt = round(max(1.4 * p_mean, 60.0), 2)
        out = [{**base, "timestamp": _daytime(now) - timedelta(seconds=50 * (5 - i)), "amount": round(amt * (0.9 + 0.08 * i), 2),
                "merchant": "GiftVault", "merchant_category": "gift_cards", "transaction_type": "purchase"} for i in range(6)]
    elif sid == "new_beneficiary_large":
        out = [{**base, "timestamp": _daytime(now), "amount": round(max(9 * t_mean, 2500.0), 2), "merchant": "Bank Transfer",
                "merchant_category": "transfer", "transaction_type": "transfer", "payment_method": "bank_transfer", "beneficiary": new_ben}]
    elif sid == "unusual_international":
        out = [{**base, "timestamp": _daytime(now), "amount": round(max(10 * p_mean, 1800.0), 2), "merchant": "CoinHarbor",
                "merchant_category": "crypto_exchange", "transaction_type": "purchase", "location": "Lagos", "country": "Nigeria"}]
    elif sid == "late_night":
        out = [{**base, "timestamp": _recent_past(2, 40, now), "amount": round(max(6 * p_mean, 400.0), 2), "merchant": "LuckyStreak Casino",
                "merchant_category": "gambling", "transaction_type": "purchase"}]
    elif sid == "account_takeover":
        t0 = _recent_past(3, 8, now)
        fail_amt = round(max(2 * t_mean, 400.0), 2)
        common = {**base, "location": "Bucharest", "country": "Romania", "merchant": "Bank Transfer", "merchant_category": "transfer",
                  "transaction_type": "transfer", "payment_method": "bank_transfer", "beneficiary": new_ben}
        out = [{**common, "timestamp": t0 + timedelta(seconds=75 * i), "amount": fail_amt, "status": "failed"} for i in range(3)]
        out.append({**common, "timestamp": t0 + timedelta(seconds=75 * 3 + 40), "amount": round(max(14 * t_mean, 5000.0), 2)})
    elif sid == "custom":
        out = [{**base, "timestamp": now, "amount": 100.0, "merchant": "Custom merchant", "merchant_category": "other", "transaction_type": "purchase"}]
    else:
        raise ValueError(f"Unknown scenario '{scenario_id}'")
    # user overrides apply to the final (main) transaction of the scenario
    last = out[-1]
    for k, v in o.items():
        if v is not None:
            last[k] = v
    if last["transaction_type"] != "transfer":
        last["beneficiary"] = None
    return out


def run_scenario(db: Session, scenario_id: str, customer_id: str | None, overrides: dict[str, Any], actor: str) -> dict[str, Any]:
    if scenario_id not in {s["id"] for s in SCENARIOS}:
        raise ValueError(f"Unknown scenario '{scenario_id}'")
    cust = pick_customer(db, scenario_id, customer_id)
    payloads = build_scenario(db, scenario_id, cust, overrides)
    payloads.sort(key=lambda p: p["timestamp"])
    runs = [analyze_and_store(db, p, source="simulator", trigger="simulator", actor=actor) for p in payloads]
    return {"scenario": next(s for s in SCENARIOS if s["id"] == scenario_id),
            "customer": {"id": cust.id, "name": cust.name, "home_city": cust.home_city, "home_country": cust.home_country, "segment": cust.segment},
            "runs": runs}


# ----------------------------------------------------------------------------- Risk Scenario Lab
def _lab_txn(db: Session, c: Customer, prof, p: WhatIfParams) -> tuple[dict[str, Any], dict[str, Any]]:
    now = utcnow()
    ts = now.replace(hour=p.hour, minute=30, second=0, microsecond=0)
    if ts > now:
        ts -= timedelta(days=1)
    if p.location_mode == "home":
        city, country = c.home_city, c.home_country
    elif p.location_mode == "other_domestic":
        city = next((x for x in GEO.get(c.home_country, []) if x != c.home_city and x not in prof.cities), None) or \
               next((x for x in GEO.get(c.home_country, []) if x != c.home_city), "Springfield")
        country = c.home_country
    else:
        city, country = "Lagos", "Nigeria"
    ben = None
    if p.transaction_type == "transfer":
        if p.beneficiary_mode == "known":
            ben = sorted(prof.beneficiaries)[0] if prof.beneficiaries else "BEN-1001"
        elif p.beneficiary_mode == "new":
            ben = "BEN-LAB-NEW"
    merchant = LAB_MERCHANTS.get(p.merchant_category, p.merchant_category.replace("_", " ").title())
    txn = {"id": "LAB", "customer_id": c.id, "amount": p.amount, "timestamp": ts, "merchant": merchant,
           "merchant_category": "transfer" if p.transaction_type == "transfer" else p.merchant_category,
           "location": city, "country": country, "beneficiary": ben, "transaction_type": p.transaction_type, "status": "success",
           "is_synthetic": True}
    extra = {"burst_10m": p.recent_10m, "burst_1h": p.recent_10m, "failed_24h": p.failed_24h}
    return txn, extra


def whatif_score(db: Session, p: WhatIfParams) -> dict[str, Any]:
    c = db.get(Customer, p.customer_id)
    if c is None:
        raise KeyError(p.customer_id)
    prof = load_profile(db, c)  # the customer's CURRENT behavioural profile
    txn, extra = _lab_txn(db, c, prof, p)
    out = Orchestrator(ensure_model(db)).analyze(txn, prof, extra=extra, use_llm=False)
    r = out["result"]
    return {"score": r["score"], "level": r["level"], "rule_points": r["rule_points"], "ml_points": r["ml_points"],
            "factors": r["factors"], "action": out["action"], "explanation": out["explanation"]["text"],
            "counterfactuals": out["explanation"]["counterfactuals"], "limitations": out["explanation"]["limitations"],
            "profile": {"baseline_mean": round(out["features"]["baseline_mean"], 2), "history_size": out["features"]["baseline_n"]}}
