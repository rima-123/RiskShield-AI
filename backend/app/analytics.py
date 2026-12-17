"""Aggregations for the dashboard, risk intelligence and financial impact views.

Every number is computed from the database at request time. Nothing is hard-coded.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .config import REPO_ROOT
from .db import AgentRun, Alert, Customer, Transaction
from .scoring import ML_WEIGHT, WEIGHT_TABLE
from .services import get_model, txn_to_dict

EXPOSURE = (Transaction.transaction_type != "salary") & (Transaction.status != "failed")
AVG_REVIEW_MINUTES = 6  # assumption used only for the labelled workload ESTIMATE
EVAL_PATH = REPO_ROOT / "docs" / "evaluation_results.json"


def _f(v: Any) -> float:
    return float(v or 0.0)


def reference_time(db: Session) -> datetime | None:
    """Latest transaction timestamp: 'today' means the most recent 24h of data, so the demo never looks empty."""
    return db.execute(select(func.max(Transaction.timestamp))).scalar()


def factor_frequency(db: Session, since: datetime | None = None, limit: int = 8) -> list[dict[str, Any]]:
    q = select(Transaction.factors).where(Transaction.risk_score >= 30)
    if since is not None:
        q = q.where(Transaction.timestamp >= since)
    cnt: Counter[str] = Counter()
    pts: defaultdict[str, float] = defaultdict(float)
    labels: dict[str, str] = {}
    n = 0
    for (factors,) in db.execute(q):
        n += 1
        for fac in factors or []:
            if fac["key"] == "ml_anomaly":  # present in almost every flagged txn, so it would drown out the business-rule factors
                continue
            cnt[fac["key"]] += 1
            pts[fac["key"]] += fac["points"]
            labels[fac["key"]] = fac["label"]
    out = [{"key": k, "label": labels[k], "count": c, "avg_points": round(pts[k] / c, 1),
            "share_of_flagged": round(c / n * 100, 1) if n else 0.0} for k, c in cnt.most_common(limit)]
    return out


def counts_by_level(db: Session, since: datetime | None = None) -> dict[str, Any]:
    q = select(Transaction.risk_level, func.count(), func.sum(case((EXPOSURE, Transaction.amount), else_=0.0)))
    if since is not None:
        q = q.where(Transaction.timestamp >= since)
    res = {"high": [0, 0.0], "medium": [0, 0.0], "low": [0, 0.0]}
    for lvl, n, v in db.execute(q.group_by(Transaction.risk_level)):
        if lvl in res:
            res[lvl] = [n, _f(v)]
    return {"counts": {k: v[0] for k, v in res.items()}, "values": {k: round(v[1], 2) for k, v in res.items()}}


def alert_counts(db: Session) -> dict[str, Any]:
    st = {"pending": 0, "investigating": 0, "resolved": 0}
    for s, n in db.execute(select(Alert.status, func.count()).group_by(Alert.status)):
        st[s] = n
    sev = {"high": 0, "medium": 0}
    for s, n in db.execute(select(Alert.severity, func.count()).where(Alert.status != "resolved").group_by(Alert.severity)):
        sev[s] = n
    total = sum(st.values())
    return {"by_status": st, "open_by_severity": sev, "total": total, "active": st["pending"] + st["investigating"],
            "resolution_rate": round(st["resolved"] / total * 100, 1) if total else 0.0}


def open_exposure(db: Session) -> dict[str, float]:
    q = select(Alert.severity, func.sum(Transaction.amount)).join(Transaction, Transaction.id == Alert.transaction_id) \
        .where(Alert.status != "resolved").where(EXPOSURE).group_by(Alert.severity)
    d = {"high": 0.0, "medium": 0.0}
    for sev, v in db.execute(q):
        d[sev] = _f(v)
    return {"high": round(d["high"], 2), "medium": round(d["medium"], 2), "total": round(d["high"] + d["medium"], 2)}


def daily_trend(db: Session, days: int = 30) -> list[dict[str, Any]]:
    ref = reference_time(db)
    if ref is None:
        return []
    start = (ref - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = func.date(Transaction.timestamp)
    q = select(day, func.count(), func.avg(Transaction.risk_score),
               func.sum(case((Transaction.risk_score >= 30, 1), else_=0)),
               func.sum(case((Transaction.risk_score >= 70, 1), else_=0)),
               func.sum(case((EXPOSURE, Transaction.amount), else_=0.0)),
               func.sum(case(((Transaction.risk_score >= 30) & EXPOSURE, Transaction.amount), else_=0.0))
               ).where(Transaction.timestamp >= start).group_by(day).order_by(day)
    return [{"date": d, "transactions": n, "avg_score": round(_f(a), 2), "flagged": int(fl or 0), "high": int(hi or 0),
             "value": round(_f(v), 2), "flagged_value": round(_f(fv), 2)} for d, n, a, fl, hi, v, fv in db.execute(q)]


def local_summary(db: Session) -> str:
    ref = reference_time(db)
    if ref is None:
        return "No transactions are loaded yet."
    since = ref - timedelta(hours=24)
    lv = counts_by_level(db, since)
    n = sum(lv["counts"].values())
    flagged = lv["counts"]["high"] + lv["counts"]["medium"]
    fval = lv["values"]["high"] + lv["values"]["medium"]
    tot = float(db.execute(select(func.sum(case((EXPOSURE, Transaction.amount), else_=0.0))).where(Transaction.timestamp >= since)).scalar() or 0)
    al = alert_counts(db)
    top = factor_frequency(db, since, 3)
    s = (f"In the latest 24 hours of data (to {ref:%Y-%m-%d %H:%M}), {n} transactions worth ${tot:,.0f} were analyzed. "
         f"{flagged} were flagged for attention ({lv['counts']['high']} high, {lv['counts']['medium']} medium), totalling ${fval:,.0f} of flagged value. ")
    if top:
        s += "The most frequent risk factors were " + ", ".join(f"{t['label'].lower()} ({t['count']})" for t in top) + ". "
    s += (f"{al['active']} alerts are currently open ({al['open_by_severity']['high']} high severity); "
          "high-severity items should be reviewed first. Flagged value is an exposure indicator, not confirmed loss.")
    return s


def dashboard(db: Session) -> dict[str, Any]:
    ref = reference_time(db)
    lv = counts_by_level(db)
    total = sum(lv["counts"].values())
    tot_val = float(db.execute(select(func.sum(case((EXPOSURE, Transaction.amount), else_=0.0)))).scalar() or 0)
    avg = float(db.execute(select(func.avg(Transaction.risk_score))).scalar() or 0)
    al = alert_counts(db)
    exp = open_exposure(db)
    recent = db.execute(select(Transaction, Customer.name).join(Customer, Customer.id == Transaction.customer_id)
                        .where(Transaction.risk_score >= 30).order_by(Transaction.timestamp.desc(), Transaction.id.desc()).limit(8)).all()
    runs = db.execute(select(AgentRun, Transaction).join(Transaction, Transaction.id == AgentRun.transaction_id)
                      .order_by(AgentRun.started_at.desc(), AgentRun.id.desc()).limit(10)).all()
    feed = [{"run_id": r.id, "transaction_id": t.id, "started_at": r.started_at.isoformat(), "total_ms": r.total_ms,
             "trigger": r.trigger, "score": t.risk_score, "level": t.risk_level, "action": t.recommended_action,
             "customer_id": t.customer_id, "amount": t.amount, "llm_used": r.llm_used} for r, t in runs]
    return {
        "reference_time": ref.isoformat() if ref else None,
        "kpis": {
            "total_transactions": total, "total_value": round(tot_val, 2),
            "high": lv["counts"]["high"], "medium": lv["counts"]["medium"], "low": lv["counts"]["low"],
            "high_value": lv["values"]["high"], "flagged_value": round(lv["values"]["high"] + lv["values"]["medium"], 2),
            "open_exposure": exp["total"], "avg_risk_score": round(avg, 2), "active_alerts": al["active"],
            "high_alerts_open": al["open_by_severity"]["high"], "resolution_rate": al["resolution_rate"],
        },
        "alerts": al,
        "distribution": [{"level": k, "count": v, "value": lv["values"][k]} for k, v in lv["counts"].items()],
        "trend": daily_trend(db, 30),
        "recent_suspicious": [dict(txn_to_dict(t), customer_name=nm) for t, nm in recent],
        "agent_feed": feed,
        "top_factors": factor_frequency(db, None, 6),
        "summary": {"text": local_summary(db), "source": "local"},
        "definitions": {
            "value": "Outgoing, non-failed transaction amounts (salary credits and failed attempts excluded).",
            "flagged_value": "Value of Medium + High risk transactions. An exposure indicator, NOT confirmed fraud or prevented loss.",
            "open_exposure": "Value of flagged transactions whose alert is still pending or investigating.",
        },
    }


def risk_intelligence(db: Session) -> dict[str, Any]:
    cat = db.execute(select(Transaction.merchant_category, func.count(), func.avg(Transaction.risk_score),
                            func.sum(case((Transaction.risk_score >= 30, 1), else_=0)))
                     .group_by(Transaction.merchant_category).order_by(func.avg(Transaction.risk_score).desc()).limit(12)).all()
    hours: dict[int, list[float]] = defaultdict(lambda: [0, 0.0, 0])
    for ts, sc in db.execute(select(Transaction.timestamp, Transaction.risk_score)):
        h = hours[ts.hour]
        h[0] += 1
        h[1] += sc or 0.0
        h[2] += 1 if (sc or 0) >= 30 else 0
    cust = db.execute(select(Transaction.customer_id, Customer.name, func.count(),
                             func.sum(case((Transaction.risk_score >= 30, 1), else_=0)),
                             func.sum(case((Transaction.risk_score >= 70, 1), else_=0)), func.avg(Transaction.risk_score))
                      .join(Customer, Customer.id == Transaction.customer_id).group_by(Transaction.customer_id)
                      .order_by(func.sum(case((Transaction.risk_score >= 30, 1), else_=0)).desc()).limit(8)).all()
    acts = {a or "n/a": n for a, n in db.execute(select(Transaction.recommended_action, func.count()).group_by(Transaction.recommended_action))}
    m = get_model()
    evaluation = None
    if EVAL_PATH.exists():
        try:
            evaluation = json.loads(EVAL_PATH.read_text())
        except Exception:
            evaluation = None
    return {
        "factors": factor_frequency(db, None, 10),
        "by_category": [{"category": c, "transactions": n, "avg_score": round(_f(a), 1), "flagged": int(f or 0)} for c, n, a, f in cat],
        "by_hour": [{"hour": h, "transactions": v[0], "avg_score": round(v[1] / v[0], 2) if v[0] else 0, "flagged": v[2]} for h, v in sorted(hours.items())],
        "top_customers": [{"customer_id": c, "name": nm, "transactions": n, "flagged": int(f or 0), "high": int(h or 0), "avg_score": round(_f(a), 1)}
                          for c, nm, n, f, h, a in cust],
        "actions": acts,
        "model": {"type": "IsolationForest (150 trees) + transparent rules", "ml_weight": ML_WEIGHT, "trained_on": m.n_train if m else None,
                  "trained_until": m.trained_until if m else None, "features": m.feature_names if m else [], "weights": WEIGHT_TABLE,
                  "note": "Unsupervised model fitted on the earliest 60% of the demo data; no labels used for training."},
        "evaluation": evaluation,
    }


def impact(db: Session) -> dict[str, Any]:
    lv = counts_by_level(db)
    al = alert_counts(db)
    exp = open_exposure(db)
    flagged_value = lv["values"]["high"] + lv["values"]["medium"]
    rej = db.execute(select(func.count(), func.sum(Transaction.amount)).select_from(Alert).join(Transaction, Transaction.id == Alert.transaction_id)
                     .where(Alert.resolution == "rejected").where(EXPOSURE)).one()
    appr = db.execute(select(func.count()).select_from(Alert).where(Alert.resolution == "approved")).scalar() or 0
    live_decisions = db.execute(select(func.count()).select_from(Alert).where(Alert.status == "resolved")
                                .where(Alert.resolved_by != "simulated-analyst")).scalar() or 0
    reviewed = al["by_status"]["resolved"] + al["by_status"]["investigating"]
    metrics = [
        {"key": "flagged_value", "label": "Total flagged transaction value", "value": round(flagged_value, 2), "unit": "usd", "type": "calculated",
         "definition": "Sum of outgoing amounts for Medium and High risk transactions. Not confirmed fraud."},
        {"key": "high_risk_value", "label": "High-risk exposure", "value": lv["values"]["high"], "unit": "usd", "type": "calculated",
         "definition": "Sum of outgoing amounts for High risk transactions."},
        {"key": "open_exposure", "label": "Open exposure (unresolved alerts)", "value": exp["total"], "unit": "usd", "type": "calculated",
         "definition": "Value of flagged transactions whose alert is still pending or investigating."},
        {"key": "reviewed", "label": "Transactions reviewed", "value": reviewed, "unit": "count", "type": "calculated",
         "definition": "Alerts that are being investigated or already resolved."},
        {"key": "resolution_rate", "label": "Review resolution rate", "value": al["resolution_rate"], "unit": "percent", "type": "calculated",
         "definition": "Resolved alerts divided by all alerts. Older seeded alerts were resolved by a simulated analyst."},
        {"key": "rejected_value", "label": "Value of payments rejected by reviewers", "value": round(_f(rej[1]), 2), "unit": "usd", "type": "simulated",
         "definition": f"Mostly simulated demo history ({live_decisions} decisions were made live in this session). Not a measure of prevented fraud loss."},
        {"key": "workload", "label": "Estimated review workload (hours)", "value": round(al["active"] * AVG_REVIEW_MINUTES / 60, 1), "unit": "hours", "type": "estimate",
         "definition": f"ESTIMATE: open alerts x an assumed {AVG_REVIEW_MINUTES} minutes per review."},
    ]
    return {"metrics": metrics, "distribution": lv, "alerts": al, "decisions": {"rejected": rej[0] or 0, "approved": appr},
            "trend": daily_trend(db, 30),
            "disclaimer": "Flagged value is exposure under review, not confirmed fraud losses prevented."}
