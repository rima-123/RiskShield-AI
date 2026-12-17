"""Persistence and workflow services: analysis storage, alerts/cases, audit log, seeding, CSV ingest."""
from __future__ import annotations

import random
import threading
from datetime import datetime, timedelta
from typing import Any, Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents import Orchestrator
from .batch import featurize, fit_model
from .config import settings
from .db import Alert, AgentRun, AuditLog, CaseNote, Customer, Transaction, drop_all, init_db, utcnow
from .features import DEBIT_TYPES, Profile, to_vector
from .scoring import RiskModel, combine
from .synthetic import generate_dataset

_lock = threading.Lock()
_model: RiskModel | None = None

TXN_COLS = ("id", "customer_id", "amount", "currency", "timestamp", "merchant", "merchant_category", "location",
            "country", "payment_method", "beneficiary", "transaction_type", "status", "is_synthetic_anomaly",
            "anomaly_type", "source", "risk_score", "risk_level", "rule_points", "ml_score", "recommended_action",
            "analyzed_at")


# ----------------------------------------------------------------------------- model handling
def get_model() -> RiskModel | None:
    global _model
    if _model is None:
        _model = RiskModel.load(settings.model_path)
    return _model


def set_model(m: RiskModel) -> None:
    global _model
    _model = m
    try:
        m.save(settings.model_path)
    except Exception:  # pragma: no cover - disk issues must not break the app
        pass


def ensure_model(db: Session) -> RiskModel:
    """Load the persisted model, or retrain it from the database (first 60% of time)."""
    m = get_model()
    if m is not None:
        return m
    rows = db.execute(select(Transaction).order_by(Transaction.timestamp)).scalars().all()
    custs = [{"id": c.id, "home_city": c.home_city, "home_country": c.home_country} for c in db.execute(select(Customer)).scalars()]
    txns = [_row_to_input(r) for r in rows]
    feats, _ = featurize(custs, txns)
    n_train = max(50, int(len(txns) * 0.6))
    m = fit_model(feats, n_train, txns[min(n_train, len(txns)) - 1]["timestamp"].isoformat() if txns else None)
    set_model(m)
    return m


# ----------------------------------------------------------------------------- helpers
def audit(db: Session, actor: str, action: str, entity_type: str, entity_id: str, details: dict[str, Any] | None = None,
          when: datetime | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, entity_type=entity_type, entity_id=str(entity_id), details=details,
                    timestamp=when or utcnow()))


def _row_to_input(t: Transaction) -> dict[str, Any]:
    return {c: getattr(t, c) for c in ("id", "customer_id", "amount", "timestamp", "merchant", "merchant_category", "location",
                                       "country", "beneficiary", "transaction_type", "status")}


def txn_to_dict(t: Transaction, detail: bool = False) -> dict[str, Any]:
    d = {c: getattr(t, c) for c in TXN_COLS}
    d["timestamp"] = t.timestamp.isoformat()
    d["analyzed_at"] = t.analyzed_at.isoformat() if t.analyzed_at else None
    if detail:
        d.update(factors=t.factors or [], explanation=t.explanation, analysis=t.analysis or {})
    return d


def alert_to_dict(a: Alert, with_txn: bool = True, with_notes: bool = False) -> dict[str, Any]:
    d = {"id": a.id, "transaction_id": a.transaction_id, "severity": a.severity, "status": a.status,
         "resolution": a.resolution, "recommended_action": a.recommended_action,
         "created_at": a.created_at.isoformat(), "updated_at": a.updated_at.isoformat(),
         "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None, "resolved_by": a.resolved_by}
    if with_txn:
        d["transaction"] = txn_to_dict(a.transaction)
    if with_notes:
        d["notes"] = [{"id": n.id, "author": n.author, "note": n.note, "created_at": n.created_at.isoformat()} for n in a.notes]
    return d


def load_profile(db: Session, customer: Customer, before: datetime | None = None) -> Profile:
    """Rebuild a customer's behavioural baseline from stored history (strictly before `before`)."""
    prof = Profile(customer.home_city, customer.home_country)
    q = select(Transaction.timestamp, Transaction.amount, Transaction.merchant, Transaction.merchant_category,
               Transaction.location, Transaction.country, Transaction.beneficiary, Transaction.transaction_type,
               Transaction.status).where(Transaction.customer_id == customer.id)
    if before is not None:
        q = q.where(Transaction.timestamp < before)
    for r in db.execute(q.order_by(Transaction.timestamp)):
        prof.update({"timestamp": r[0], "amount": r[1], "merchant": r[2], "merchant_category": r[3], "location": r[4],
                     "country": r[5], "beneficiary": r[6], "transaction_type": r[7], "status": r[8]})
    return prof


def next_txn_id(db: Session) -> str:
    last = db.execute(select(func.max(Transaction.id)).where(Transaction.id.like("TXN-%"))).scalar()
    n = int(last.split("-")[1]) + 1 if last else 1
    return f"TXN-{n:06d}"


# ----------------------------------------------------------------------------- live analysis
def _apply_analysis(t: Transaction, out: dict[str, Any], when: datetime) -> None:
    r = out["result"]
    t.risk_score, t.risk_level = r["score"], r["level"]
    t.rule_points, t.ml_score = r["rule_points"], r["ml_score"]
    t.factors = [{k: v for k, v in f.items()} for f in r["factors"]]
    t.explanation = out["explanation"]["text"]
    t.recommended_action = out["action"]["action"]
    t.analysis = out["analysis"]
    t.analyzed_at = when


def _upsert_alert(db: Session, t: Transaction, out: dict[str, Any], actor: str) -> Alert | None:
    action = out["action"]
    existing = db.execute(select(Alert).where(Alert.transaction_id == t.id)).scalar_one_or_none()
    if not action["alert_required"]:
        return existing
    if existing:
        if existing.status in ("pending", "investigating"):
            existing.severity, existing.recommended_action, existing.updated_at = t.risk_level, action["action"], utcnow()
        return existing
    a = Alert(transaction_id=t.id, severity=t.risk_level, recommended_action=action["action"], status="pending")
    db.add(a)
    db.flush()
    audit(db, "response-agent", "alert_created", "alert", str(a.id),
          {"transaction_id": t.id, "severity": t.risk_level, "score": t.risk_score, "recommended_action": action["action"]})
    return a


def analyze_and_store(db: Session, payload: dict[str, Any], *, source: str = "api", trigger: str = "api",
                      actor: str = "api", use_llm: bool = True, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Persist a transaction and run it through the four-agent pipeline."""
    cust = db.get(Customer, payload["customer_id"])
    if cust is None:
        raise KeyError(f"Customer {payload['customer_id']} not found")
    model = ensure_model(db)
    with _lock:
        txn = {**payload}
        txn.setdefault("timestamp", utcnow())
        txn["id"] = txn.get("id") or next_txn_id(db)
        profile = load_profile(db, cust, before=txn["timestamp"])
        orch = Orchestrator(model)
        out = orch.analyze({**txn, "is_synthetic": True}, profile, extra=extra, use_llm=use_llm)
        t = Transaction(
            id=txn["id"], customer_id=cust.id, amount=float(txn["amount"]), currency=txn.get("currency", "USD"),
            timestamp=txn["timestamp"], merchant=txn["merchant"], merchant_category=txn.get("merchant_category", "other"),
            location=txn["location"], country=txn["country"], payment_method=txn.get("payment_method", "card"),
            beneficiary=txn.get("beneficiary"), transaction_type=txn["transaction_type"], status=txn.get("status", "success"),
            source=source, is_synthetic_anomaly=txn.get("is_synthetic_anomaly"), anomaly_type=txn.get("anomaly_type"))
        now = utcnow()
        _apply_analysis(t, out, now)
        db.add(t)
        db.flush()
        run = AgentRun(transaction_id=t.id, started_at=now, total_ms=out["total_ms"], steps=out["steps"],
                       llm_used=out["explanation"]["source"] == "llm", trigger=trigger)
        db.add(run)
        audit(db, "agent-orchestrator", "transaction_analyzed", "transaction", t.id,
              {"score": t.risk_score, "level": t.risk_level, "action": t.recommended_action, "source": source, "trigger": trigger,
               "requested_by": actor})
        alert = _upsert_alert(db, t, out, actor)
        db.commit()
        db.refresh(t)
        db.refresh(run)
    return {"transaction": txn_to_dict(t, detail=True),
            "agent_run": {"id": run.id, "total_ms": run.total_ms, "steps": run.steps, "llm_used": run.llm_used, "trigger": run.trigger,
                          "started_at": run.started_at.isoformat()},
            "alert": alert_to_dict(alert, with_txn=False) if alert else None,
            "explanation": out["explanation"], "action": out["action"], "ml_score": out["ml_score"]}


def reanalyze(db: Session, txn_id: str, actor: str = "analyst") -> dict[str, Any]:
    """Re-run the pipeline for a stored transaction using only history before it."""
    t = db.get(Transaction, txn_id)
    if t is None:
        raise KeyError(txn_id)
    cust = db.get(Customer, t.customer_id)
    model = ensure_model(db)
    prof = load_profile(db, cust, before=t.timestamp)
    out = Orchestrator(model).analyze(_row_to_input(t), prof, use_llm=True)
    now = utcnow()
    _apply_analysis(t, out, now)
    run = AgentRun(transaction_id=t.id, started_at=now, total_ms=out["total_ms"], steps=out["steps"],
                   llm_used=out["explanation"]["source"] == "llm", trigger="reanalysis")
    db.add(run)
    audit(db, actor, "transaction_reanalyzed", "transaction", t.id, {"score": t.risk_score, "level": t.risk_level})
    alert = _upsert_alert(db, t, out, actor)
    db.commit()
    db.refresh(run)
    return {"transaction": txn_to_dict(t, detail=True),
            "agent_run": {"id": run.id, "total_ms": run.total_ms, "steps": run.steps, "llm_used": run.llm_used, "trigger": run.trigger,
                          "started_at": run.started_at.isoformat()},
            "alert": alert_to_dict(alert, with_txn=False) if alert else None,
            "explanation": out["explanation"], "action": out["action"], "ml_score": out["ml_score"]}


# ----------------------------------------------------------------------------- batch (seed + CSV upload)
def _analyze_batch(customers: list[dict[str, Any]], txns: list[dict[str, Any]], model: RiskModel,
                   prior: list[dict[str, Any]] | None = None, precomputed: list[dict[str, Any]] | None = None
                   ) -> list[dict[str, Any]]:
    """Score `txns` (sorted chronologically) with the full agent pipeline. `prior` rows only provide history."""
    prior = prior or []
    if precomputed is not None:  # features already aligned with `txns` order (seed path)
        merged, feats_all = txns, precomputed
    else:
        merged = sorted(prior + txns, key=lambda t: (t["timestamp"], t["id"]))
        feats_all, _ = featurize(customers, merged)
    keys = {t["id"] for t in txns}
    idx = [i for i, t in enumerate(merged) if t["id"] in keys]
    feats = [feats_all[i] for i in idx]
    ordered = [merged[i] for i in idx]
    ml = model.ml_scores([to_vector(f) for f in feats])
    orch = Orchestrator(model)
    dummy = Profile("", "")
    outs = []
    for t, f, m in zip(ordered, feats, ml):
        flagged = combine(f, m)["score"] >= 30
        outs.append((t, orch.analyze({**t, "is_synthetic": True}, dummy, precomputed_features=f, precomputed_ml=m,
                                     full_detail=flagged, record_steps=flagged)))
    return outs


def _persist_batch(db: Session, outs: list[tuple[dict[str, Any], dict[str, Any]]], source: str, trigger: str,
                   when_from_txn: bool, rng: random.Random | None = None, anchor: datetime | None = None) -> dict[str, int]:
    tx_rows, runs, alerts_meta = [], [], []
    for t, out in outs:
        r = out["result"]
        when = t["timestamp"] if when_from_txn else utcnow()
        tx_rows.append(dict(
            id=t["id"], customer_id=t["customer_id"], amount=t["amount"], currency=t.get("currency", "USD"),
            timestamp=t["timestamp"], merchant=t["merchant"], merchant_category=t.get("merchant_category", "other"),
            location=t["location"], country=t["country"], payment_method=t.get("payment_method", "card"),
            beneficiary=t.get("beneficiary"), transaction_type=t["transaction_type"], status=t.get("status", "success"),
            is_synthetic_anomaly=t.get("is_anomaly"), anomaly_type=t.get("anomaly_type"), source=source,
            risk_score=r["score"], risk_level=r["level"], rule_points=r["rule_points"], ml_score=r["ml_score"],
            factors=r["factors"], explanation=out["explanation"]["text"], recommended_action=out["action"]["action"],
            analysis=out["analysis"], analyzed_at=when))
        if out["action"]["alert_required"]:
            runs.append(dict(transaction_id=t["id"], started_at=when, total_ms=out["total_ms"], steps=out["steps"],
                             llm_used=False, trigger=trigger))
            alerts_meta.append((t, out, when))
    db.bulk_insert_mappings(Transaction, tx_rows)
    db.flush()
    db.bulk_insert_mappings(AgentRun, runs)
    n_resolved = 0
    created: list[tuple[Alert, dict[str, Any], dict[str, Any], datetime]] = []
    for t, out, when in alerts_meta:
        a = Alert(transaction_id=t["id"], severity=out["result"]["level"], recommended_action=out["action"]["action"],
                  status="pending", created_at=when, updated_at=when)
        # Seeded history: simulate that analysts already worked through older alerts (clearly labelled as simulated).
        if rng is not None and anchor is not None and when < anchor - timedelta(days=3):
            roll = rng.random()
            if roll < 0.68:
                truth = bool(t.get("is_anomaly"))
                reject = truth if rng.random() > 0.08 else not truth
                a.status, a.resolution = "resolved", "rejected" if reject else "approved"
                a.resolved_at = when + timedelta(hours=rng.uniform(0.5, 40))
                a.resolved_by = "simulated-analyst"
                a.updated_at = a.resolved_at
                a.notes.append(CaseNote(author="simulated-analyst", created_at=a.resolved_at,
                                        note="[Simulated demo history] Reviewed evidence; " + ("payment blocked." if reject else "payment released.")))
                n_resolved += 1
            elif roll < 0.76:
                a.status = "investigating"
        db.add(a)
        created.append((a, t, out, when))
    db.flush()
    for a, t, out, when in created:  # case history for seeded alerts
        audit(db, "response-agent", "alert_created", "alert", str(a.id),
              {"transaction_id": t["id"], "severity": a.severity, "score": out["result"]["score"],
               "recommended_action": a.recommended_action}, when)
        if a.status == "resolved":
            audit(db, a.resolved_by or "analyst", "transaction_approved" if a.resolution == "approved" else "transaction_rejected", "alert",
                  str(a.id), {"transaction_id": t["id"], "decision": a.resolution, "simulated": True}, a.resolved_at)
    n_alerts = len(alerts_meta)
    return {"transactions": len(tx_rows), "alerts": n_alerts, "agent_runs": len(runs), "simulated_resolved": n_resolved}


def seed_demo(db: Session, anchor: datetime | None = None) -> dict[str, Any]:
    """Generate the synthetic dataset, fit the Isolation Forest on the first 60% (time), score everything."""
    anchor = anchor or utcnow().replace(second=0, microsecond=0)
    customers, txns = generate_dataset(seed=settings.seed, anchor=anchor, n_customers=settings.n_customers,
                                       n_days=settings.n_days)
    db.bulk_insert_mappings(Customer, [dict(c, synthetic=True) for c in customers])
    feats, _ = featurize(customers, txns)
    n_train = int(len(txns) * 0.6)
    model = fit_model(feats, n_train, txns[n_train - 1]["timestamp"].isoformat())
    set_model(model)
    outs = _analyze_batch(customers, txns, model, precomputed=feats)
    rng = random.Random(settings.seed + 1)
    stats = _persist_batch(db, outs, "seed", "seed", True, rng, anchor)
    audit(db, "seed-script", "demo_dataset_seeded", "system", "demo",
          {**stats, "seed": settings.seed, "anchor": anchor.isoformat(), "customers": len(customers),
           "model_trained_on": n_train, "synthetic": True})
    db.commit()
    return {**stats, "customers": len(customers), "model_trained_on": n_train}


def reset_demo(db: Session) -> dict[str, Any]:
    db.close()
    drop_all()
    init_db()
    from .db import SessionLocal
    with SessionLocal() as s:
        stats = seed_demo(s)
    return stats


def ingest_rows(db: Session, rows: list[dict[str, Any]], actor: str = "csv-upload") -> dict[str, Any]:
    """Score validated uploaded rows with full agent pipeline (batch mode) and persist them."""
    model = ensure_model(db)
    cust_ids = {r["customer_id"] for r in rows}
    customers = []
    for cid in cust_ids:
        c = db.get(Customer, cid)
        if c is None:
            first = next(r for r in rows if r["customer_id"] == cid)
            c = Customer(id=cid, name=f"Uploaded customer {cid}", segment="uploaded", home_city=first["location"],
                         home_country=first["country"], synthetic=False)
            db.add(c)
        customers.append({"id": c.id, "home_city": c.home_city, "home_country": c.home_country})
    db.flush()
    prior = []
    for cid in cust_ids:
        q = select(Transaction).where(Transaction.customer_id == cid)
        prior += [_row_to_input(t) for t in db.execute(q).scalars()]
    base = db.execute(select(func.max(Transaction.id)).where(Transaction.id.like("TXN-%"))).scalar()
    n = int(base.split("-")[1]) if base else 0
    for i, r in enumerate(sorted(rows, key=lambda r: r["timestamp"]), 1):
        r["id"] = f"TXN-{n + i:06d}"
    rows = sorted(rows, key=lambda r: r["timestamp"])
    outs = _analyze_batch(customers, rows, model, prior=prior)
    with _lock:
        stats = _persist_batch(db, outs, "upload", "upload", False)
        audit(db, actor, "csv_uploaded", "system", "upload", stats)
        db.commit()
    levels = {"high": 0, "medium": 0, "low": 0}
    for _, o in outs:
        levels[o["result"]["level"]] += 1
    return {**stats, "risk_levels": levels}


# ----------------------------------------------------------------------------- case management
def get_alert_or_raise(db: Session, alert_id: int) -> Alert:
    a = db.get(Alert, alert_id)
    if a is None:
        raise KeyError(alert_id)
    return a


def set_alert_status(db: Session, alert_id: int, status: str, actor: str) -> Alert:
    a = get_alert_or_raise(db, alert_id)
    old = a.status
    a.status = status
    a.updated_at = utcnow()
    if status != "resolved":
        a.resolution, a.resolved_at, a.resolved_by = None, None, None
    audit(db, actor, "alert_status_changed", "alert", str(a.id), {"from": old, "to": status, "transaction_id": a.transaction_id})
    db.commit()
    return a


def add_note(db: Session, alert_id: int, note: str, actor: str) -> CaseNote:
    a = get_alert_or_raise(db, alert_id)
    n = CaseNote(alert_id=a.id, author=actor, note=note)
    db.add(n)
    if a.status == "pending":
        a.status = "investigating"
    a.updated_at = utcnow()
    audit(db, actor, "note_added", "alert", str(a.id), {"length": len(note), "transaction_id": a.transaction_id})
    db.commit()
    return n


def decide_alert(db: Session, alert_id: int, decision: str, note: str | None, actor: str) -> Alert:
    """Human approval/rejection. This is the ONLY way an alert reaches 'resolved' (human-in-the-loop)."""
    a = get_alert_or_raise(db, alert_id)
    now = utcnow()
    a.status, a.resolution = "resolved", "approved" if decision == "approve" else "rejected"
    a.resolved_at, a.resolved_by, a.updated_at = now, actor, now
    if note:
        db.add(CaseNote(alert_id=a.id, author=actor, note=note))
    audit(db, actor, "transaction_approved" if decision == "approve" else "transaction_rejected", "alert", str(a.id),
          {"transaction_id": a.transaction_id, "decision": a.resolution, "note_provided": bool(note),
           "recommended_action": a.recommended_action, "simulated": True})
    db.commit()
    return a


def alert_history(db: Session, alert: Alert) -> list[dict[str, Any]]:
    rows = db.execute(select(AuditLog).where(
        ((AuditLog.entity_type == "alert") & (AuditLog.entity_id == str(alert.id))) |
        ((AuditLog.entity_type == "transaction") & (AuditLog.entity_id == alert.transaction_id))
    ).order_by(AuditLog.timestamp, AuditLog.id)).scalars().all()
    return [{"id": r.id, "timestamp": r.timestamp.isoformat(), "actor": r.actor, "action": r.action, "details": r.details} for r in rows]


def is_debit(t: Transaction) -> bool:
    return t.transaction_type in DEBIT_TYPES
