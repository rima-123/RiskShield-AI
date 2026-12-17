"""REST API (all routes under /api). Interactive docs: /docs (Swagger) and /redoc."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import analytics, copilot, llm, reports, services, simulator
from .agents import Orchestrator
from .config import settings
from .db import AgentRun, Alert, AuditLog, Customer, Transaction, get_db
from .features import DEBIT_TYPES
from .schemas import CopilotIn, DecisionIn, NoteIn, SimulatorRunIn, StatusIn, TransactionIn, WhatIfIn
from .scoring import HIGH_MIN, LOW_MAX, ML_WEIGHT, WEIGHT_TABLE
from .synthetic import GEO

VERSION = "1.0.0"
router = APIRouter(prefix="/api")

RiskLevel = Literal["low", "medium", "high"]


# ----------------------------------------------------------------------------- health / settings / demo
@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    n = db.execute(select(func.count()).select_from(Transaction)).scalar() or 0
    return {"status": "ok", "version": VERSION, "database": "ok", "transactions": n, "model_loaded": services.get_model() is not None,
            "llm": llm.provider_label(), "time": datetime.utcnow().isoformat()}


@router.get("/settings", tags=["system"])
def get_settings(db: Session = Depends(get_db)) -> dict[str, Any]:
    m = services.get_model()
    return {"version": VERSION, "llm": {"provider": settings.llm_provider, "label": llm.provider_label(), "configured": llm.available()},
            "thresholds": {"low_max": LOW_MAX - 1, "medium_min": LOW_MAX, "high_min": HIGH_MIN}, "ml_weight": ML_WEIGHT,
            "weights": WEIGHT_TABLE, "cors_origins": settings.cors_origins, "demo_seed": settings.seed,
            "model": {"trained_on": m.n_train if m else None, "trained_until": m.trained_until if m else None},
            "disclaimer": reports.DISCLAIMER}


@router.get("/demo/status", tags=["system"])
def demo_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    q = lambda col: db.execute(select(func.count()).select_from(col)).scalar() or 0  # noqa: E731
    syn = db.execute(select(func.count()).select_from(Transaction).where(Transaction.is_synthetic_anomaly.is_not(None))).scalar() or 0
    return {"synthetic": True, "customers": q(Customer), "transactions": q(Transaction), "alerts": q(Alert), "agent_runs": q(AgentRun),
            "labelled_synthetic": syn, "seed": settings.seed, "reference_time": (analytics.reference_time(db).isoformat() if syn else None)}


@router.post("/demo/reset", tags=["system"])
def demo_reset(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Drop all data and re-seed the reproducible synthetic dataset (also retrains the model)."""
    stats = services.reset_demo(db)
    return {"status": "reset", **stats}


# ----------------------------------------------------------------------------- dashboard & analytics
@router.get("/dashboard", tags=["analytics"])
def get_dashboard(db: Session = Depends(get_db)) -> dict[str, Any]:
    return analytics.dashboard(db)


@router.get("/analytics/risk-intelligence", tags=["analytics"])
def get_risk_intelligence(db: Session = Depends(get_db)) -> dict[str, Any]:
    return analytics.risk_intelligence(db)


@router.get("/analytics/impact", tags=["analytics"])
def get_impact(db: Session = Depends(get_db)) -> dict[str, Any]:
    return analytics.impact(db)


# ----------------------------------------------------------------------------- transactions
def _filters(q, search, risk_level, transaction_type, customer_id, status, source, min_amount, max_amount, flagged_only):
    if search:
        s = search.strip()
        q = q.where(or_(Transaction.id.icontains(s, autoescape=True), Transaction.customer_id.icontains(s, autoescape=True),
                        Transaction.merchant.icontains(s, autoescape=True), Transaction.location.icontains(s, autoescape=True),
                        Transaction.beneficiary.icontains(s, autoescape=True)))
    if risk_level:
        q = q.where(Transaction.risk_level == risk_level)
    if transaction_type:
        q = q.where(Transaction.transaction_type == transaction_type)
    if customer_id:
        q = q.where(Transaction.customer_id == customer_id)
    if status:
        q = q.where(Transaction.status == status)
    if source:
        q = q.where(Transaction.source == source)
    if min_amount is not None:
        q = q.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        q = q.where(Transaction.amount <= max_amount)
    if flagged_only:
        q = q.where(Transaction.risk_score >= LOW_MAX)
    return q


@router.get("/transactions", tags=["transactions"])
def list_transactions(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), search: str | None = Query(None, max_length=80),
                      risk_level: RiskLevel | None = None, transaction_type: str | None = Query(None, pattern=r"^[a-z_]{1,20}$"),
                      customer_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,32}$"), status: Literal["success", "failed"] | None = None,
                      source: Literal["seed", "simulator", "upload", "api"] | None = None, min_amount: float | None = Query(None, ge=0),
                      max_amount: float | None = Query(None, ge=0), flagged_only: bool = False,
                      sort: Literal["timestamp", "amount", "risk_score"] = "timestamp", order: Literal["asc", "desc"] = "desc",
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    flt = (search, risk_level, transaction_type, customer_id, status, source, min_amount, max_amount, flagged_only)
    base = _filters(select(Transaction), *flt)
    total = db.execute(_filters(select(func.count()).select_from(Transaction), *flt)).scalar() or 0
    col = getattr(Transaction, sort)
    base = base.order_by(col.desc() if order == "desc" else col.asc(), Transaction.id.desc()).offset((page - 1) * page_size).limit(page_size)
    names = {c.id: c.name for c in db.execute(select(Customer)).scalars()}
    items = [dict(services.txn_to_dict(t), customer_name=names.get(t.customer_id)) for t in db.execute(base).scalars()]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, -(-total // page_size))}


@router.get("/transactions/{txn_id}", tags=["transactions"])
def get_transaction(txn_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    t = db.get(Transaction, txn_id)
    if t is None:
        raise HTTPException(404, f"Transaction {txn_id} not found")
    c = db.get(Customer, t.customer_id)
    a = db.execute(select(Alert).where(Alert.transaction_id == t.id)).scalar_one_or_none()
    run = db.execute(select(AgentRun).where(AgentRun.transaction_id == t.id).order_by(AgentRun.id.desc()).limit(1)).scalar_one_or_none()
    around = db.execute(select(Transaction).where(Transaction.customer_id == t.customer_id, Transaction.timestamp <= t.timestamp, Transaction.id != t.id)
                        .order_by(Transaction.timestamp.desc()).limit(6)).scalars().all()
    return {"transaction": services.txn_to_dict(t, detail=True),
            "customer": {"id": c.id, "name": c.name, "segment": c.segment, "home_city": c.home_city, "home_country": c.home_country} if c else None,
            "alert": services.alert_to_dict(a, with_txn=False) if a else None,
            "agent_run": {"id": run.id, "total_ms": run.total_ms, "steps": run.steps, "llm_used": run.llm_used, "trigger": run.trigger,
                          "started_at": run.started_at.isoformat()} if run else None,
            "recent_activity": [services.txn_to_dict(x) for x in around]}


@router.post("/transactions", status_code=201, tags=["transactions"])
def create_transaction(body: TransactionIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create a transaction and run the full four-agent pipeline on it."""
    try:
        return services.analyze_and_store(db, body.model_dump(exclude_none=True), source="api", trigger="api", actor="api-client")
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\""))


@router.post("/transactions/{txn_id}/analyze", tags=["transactions"])
def reanalyze_transaction(txn_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return services.reanalyze(db, txn_id)
    except KeyError:
        raise HTTPException(404, f"Transaction {txn_id} not found")


@router.post("/risk/score", tags=["risk"])
def score_only(body: TransactionIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Score a transaction WITHOUT saving it (stateless risk scoring)."""
    c = db.get(Customer, body.customer_id)
    if c is None:
        raise HTTPException(404, f"Customer {body.customer_id} not found")
    d = body.model_dump(exclude_none=True)
    d.setdefault("timestamp", datetime.utcnow())
    d["id"] = "SCORE-ONLY"
    prof = services.load_profile(db, c, before=d["timestamp"])
    out = Orchestrator(services.ensure_model(db)).analyze(d, prof, use_llm=False)
    r = out["result"]
    return {"score": r["score"], "level": r["level"], "factors": r["factors"], "explanation": out["explanation"]["text"],
            "action": out["action"], "counterfactuals": out["explanation"]["counterfactuals"], "persisted": False,
            "note": "Risk indicator, not a calibrated fraud probability."}


# ----------------------------------------------------------------------------- CSV upload
REQUIRED_COLS = ["customer_id", "amount", "timestamp", "merchant", "location", "transaction_type"]
OPTIONAL_COLS = ["currency", "merchant_category", "country", "payment_method", "beneficiary", "status"]
MAX_UPLOAD_BYTES, MAX_UPLOAD_ROWS = 5_000_000, 20_000


@router.post("/transactions/upload", tags=["transactions"])
async def upload_csv(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Validate a CSV and score the valid rows. Required columns: customer_id, amount, timestamp, merchant, location, transaction_type."""
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (limit 5 MB)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "File must be UTF-8 encoded CSV")
    reader = csv.DictReader(io.StringIO(text))
    cols = [(c or "").strip().lower() for c in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLS if c not in cols]
    if missing:
        raise HTTPException(422, f"Missing required column(s): {', '.join(missing)}. Required: {', '.join(REQUIRED_COLS)}")
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    total = 0
    homes = {c.id: c.home_country for c in db.execute(select(Customer)).scalars()}
    for i, raw_row in enumerate(reader, start=2):
        total += 1
        if total > MAX_UPLOAD_ROWS:
            raise HTTPException(413, f"Too many rows (limit {MAX_UPLOAD_ROWS})")
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        cand = {k: r[k] for k in REQUIRED_COLS + OPTIONAL_COLS if r.get(k)}
        cand.setdefault("country", homes.get(cand.get("customer_id", ""), "Unknown"))
        if "merchant_category" in cand:
            cand["merchant_category"] = cand["merchant_category"].lower().replace(" ", "_")
        for k in ("transaction_type", "payment_method", "status"):
            if k in cand:
                cand[k] = cand[k].lower().replace(" ", "_")
        try:
            tx = TransactionIn(**cand)
        except ValidationError as e:
            errors.append({"row": i, "errors": [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()][:3]})
            continue
        d = tx.model_dump(exclude_none=True)
        d.setdefault("timestamp", datetime.utcnow())
        rows.append(d)
    if not rows:
        raise HTTPException(422, {"message": "No valid rows found", "errors": errors[:50], "total_rows": total})
    result = services.ingest_rows(db, rows)
    return {"filename": file.filename, "total_rows": total, "valid_rows": len(rows), "invalid_rows": len(errors), "errors": errors[:50], **result}


# ----------------------------------------------------------------------------- agents
class AgentRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction: TransactionIn | None = None
    transaction_id: str | None = None

    @model_validator(mode="after")
    def _one(self):
        if bool(self.transaction) == bool(self.transaction_id):
            raise ValueError("Provide exactly one of 'transaction' (new) or 'transaction_id' (re-analyse)")
        return self


@router.post("/agents/run", tags=["agents"])
def run_agents(body: AgentRunIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Execute the Detection -> Risk Assessment -> Explanation -> Response pipeline."""
    try:
        if body.transaction_id:
            return services.reanalyze(db, body.transaction_id)
        return services.analyze_and_store(db, body.transaction.model_dump(exclude_none=True), source="api", trigger="api", actor="api-client")
    except KeyError as e:
        raise HTTPException(404, f"Not found: {str(e).strip(chr(39))}")


@router.get("/agents/info", tags=["agents"])
def agents_info(db: Session = Depends(get_db)) -> dict[str, Any]:
    orch = Orchestrator(services.get_model())
    runs = db.execute(select(AgentRun).order_by(AgentRun.id.desc()).limit(500)).scalars().all()
    per: dict[str, list[float]] = {}
    for r in runs:
        for s in r.steps:
            per.setdefault(s["agent"], []).append(s["duration_ms"])
    total = db.execute(select(func.count()).select_from(AgentRun)).scalar() or 0
    by_trigger = {k: v for k, v in db.execute(select(AgentRun.trigger, func.count()).group_by(AgentRun.trigger))}
    return {"agents": [{"name": a.name, "role": a.role, "avg_ms": round(sum(per.get(a.name, [0])) / max(1, len(per.get(a.name, []))), 3),
                        "samples": len(per.get(a.name, []))} for a in orch.agents],
            "total_runs": total, "runs_by_trigger": by_trigger, "llm_runs": sum(1 for r in runs if r.llm_used),
            "human_in_the_loop": "Alerts only reach 'resolved' through an explicit analyst approve/reject. Holds are recommendations; no real accounts are controlled."}


@router.get("/agents/runs", tags=["agents"])
def list_runs(limit: int = Query(25, ge=1, le=200), transaction_id: str | None = Query(None, max_length=32), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = select(AgentRun, Transaction).join(Transaction, Transaction.id == AgentRun.transaction_id)
    if transaction_id:
        q = q.where(AgentRun.transaction_id == transaction_id)
    rows = db.execute(q.order_by(AgentRun.id.desc()).limit(limit)).all()
    return [{"id": r.id, "transaction_id": r.transaction_id, "started_at": r.started_at.isoformat(), "total_ms": r.total_ms, "trigger": r.trigger,
             "score": t.risk_score, "level": t.risk_level, "action": t.recommended_action, "steps": r.steps, "llm_used": r.llm_used} for r, t in rows]


@router.get("/agents/runs/{run_id}", tags=["agents"])
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.get(AgentRun, run_id)
    if r is None:
        raise HTTPException(404, "Agent run not found")
    return {"id": r.id, "transaction_id": r.transaction_id, "started_at": r.started_at.isoformat(), "total_ms": r.total_ms, "trigger": r.trigger,
            "steps": r.steps, "llm_used": r.llm_used}


# ----------------------------------------------------------------------------- simulator, what-if, customers
@router.get("/customers", tags=["simulator"])
def list_customers(search: str | None = Query(None, max_length=60), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = select(Customer.id, Customer.name, Customer.segment, Customer.home_city, Customer.home_country, func.count(Transaction.id)) \
        .outerjoin(Transaction, Transaction.customer_id == Customer.id).group_by(Customer.id)
    if search:
        q = q.where(or_(Customer.id.icontains(search, autoescape=True), Customer.name.icontains(search, autoescape=True)))
    return [{"id": a, "name": b, "segment": c, "home_city": d, "home_country": e, "transactions": n}
            for a, b, c, d, e, n in db.execute(q.order_by(Customer.id).limit(limit))]


@router.get("/simulator/scenarios", tags=["simulator"])
def get_scenarios() -> dict[str, Any]:
    return {"scenarios": simulator.scenario_list(),
            "locations": {"countries": list(GEO)}, "transaction_types": sorted(DEBIT_TYPES | {"salary"})}


@router.post("/simulator/run", tags=["simulator"])
def run_simulator(body: SimulatorRunIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return simulator.run_scenario(db, body.scenario, body.customer_id, body.overrides.model_dump(exclude_none=True), body.analyst)
    except KeyError as e:
        raise HTTPException(404, f"Customer not found: {str(e).strip(chr(39))}")
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/whatif", tags=["simulator"])
def whatif(body: WhatIfIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Score modified parameters (and optionally a baseline) without saving anything; includes counterfactuals."""
    try:
        modified = simulator.whatif_score(db, body.params)
        baseline = simulator.whatif_score(db, body.baseline) if body.baseline else None
    except KeyError as e:
        raise HTTPException(404, f"Customer not found: {str(e).strip(chr(39))}")
    return {"modified": modified, "baseline": baseline,
            "delta": round(modified["score"] - baseline["score"], 1) if baseline else None,
            "note": "Scores use the customer's current behavioural profile and may differ slightly from stored historical scores."}


# ----------------------------------------------------------------------------- alerts & cases
@router.get("/alerts", tags=["alerts"])
def list_alerts(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), status: Literal["pending", "investigating", "resolved", "open"] | None = None,
                severity: Literal["medium", "high"] | None = None, search: str | None = Query(None, max_length=80),
                sort: Literal["created_at", "score", "amount"] = "created_at", order: Literal["asc", "desc"] = "desc",
                db: Session = Depends(get_db)) -> dict[str, Any]:
    def flt(q):
        q = q.join(Transaction, Transaction.id == Alert.transaction_id)
        if status == "open":
            q = q.where(Alert.status != "resolved")
        elif status:
            q = q.where(Alert.status == status)
        if severity:
            q = q.where(Alert.severity == severity)
        if search:
            s = search.strip()
            q = q.where(or_(Transaction.id.icontains(s, autoescape=True), Transaction.customer_id.icontains(s, autoescape=True),
                            Transaction.merchant.icontains(s, autoescape=True)))
        return q
    total = db.execute(flt(select(func.count()).select_from(Alert))).scalar() or 0
    col = {"created_at": Alert.created_at, "score": Transaction.risk_score, "amount": Transaction.amount}[sort]
    q = flt(select(Alert)).order_by(col.desc() if order == "desc" else col.asc(), Alert.id.desc()).offset((page - 1) * page_size).limit(page_size)
    return {"items": [services.alert_to_dict(a) for a in db.execute(q).scalars()], "total": total, "page": page, "page_size": page_size,
            "pages": max(1, -(-total // page_size)), "counts": analytics.alert_counts(db)}


def _alert(db: Session, alert_id: int) -> Alert:
    a = db.get(Alert, alert_id)
    if a is None:
        raise HTTPException(404, f"Alert {alert_id} not found")
    return a


@router.get("/alerts/{alert_id}", tags=["alerts"])
def get_alert(alert_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    a = _alert(db, alert_id)
    t = a.transaction
    c = db.get(Customer, t.customer_id)
    around = db.execute(select(Transaction).where(Transaction.customer_id == t.customer_id, Transaction.timestamp <= t.timestamp, Transaction.id != t.id)
                        .order_by(Transaction.timestamp.desc()).limit(6)).scalars().all()
    return {"alert": services.alert_to_dict(a, with_txn=False, with_notes=True), "transaction": services.txn_to_dict(t, detail=True),
            "customer": {"id": c.id, "name": c.name, "segment": c.segment, "home_city": c.home_city, "home_country": c.home_country} if c else None,
            "history": services.alert_history(db, a), "recent_activity": [services.txn_to_dict(x) for x in around]}


@router.patch("/alerts/{alert_id}/status", tags=["alerts"])
def patch_status(alert_id: int, body: StatusIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    _alert(db, alert_id)
    return services.alert_to_dict(services.set_alert_status(db, alert_id, body.status, body.analyst), with_txn=False)


@router.post("/alerts/{alert_id}/notes", status_code=201, tags=["alerts"])
def post_note(alert_id: int, body: NoteIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    _alert(db, alert_id)
    n = services.add_note(db, alert_id, body.note, body.analyst)
    return {"id": n.id, "author": n.author, "note": n.note, "created_at": n.created_at.isoformat()}


@router.post("/alerts/{alert_id}/decision", tags=["alerts"])
def post_decision(alert_id: int, body: DecisionIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Human approval / rejection. Recorded in the audit log. Simulated: no real payment is released or blocked."""
    _alert(db, alert_id)
    a = services.decide_alert(db, alert_id, body.decision, body.note, body.analyst)
    return services.alert_to_dict(a, with_txn=False, with_notes=True)


@router.get("/audit", tags=["alerts"])
def get_audit(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), entity_type: str | None = Query(None, max_length=30),
              entity_id: str | None = Query(None, max_length=40), action: str | None = Query(None, max_length=60),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    q = select(AuditLog)
    cq = select(func.count()).select_from(AuditLog)
    for col, v in ((AuditLog.entity_type, entity_type), (AuditLog.entity_id, entity_id), (AuditLog.action, action)):
        if v:
            q, cq = q.where(col == v), cq.where(col == v)
    total = db.execute(cq).scalar() or 0
    rows = db.execute(q.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [{"id": r.id, "timestamp": r.timestamp.isoformat(), "actor": r.actor, "action": r.action, "entity_type": r.entity_type,
                       "entity_id": r.entity_id, "details": r.details} for r in rows], "total": total, "page": page, "page_size": page_size}


# ----------------------------------------------------------------------------- copilot
@router.post("/copilot", tags=["copilot"])
def ask_copilot(body: CopilotIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    return copilot.answer(db, body.question, body.transaction_id)


# ----------------------------------------------------------------------------- reports
def _download(content: bytes | str, media: str, filename: str) -> Response:
    return Response(content=content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/reports/transactions.csv", tags=["reports"])
def report_csv(search: str | None = Query(None, max_length=80), risk_level: RiskLevel | None = None,
               transaction_type: str | None = Query(None, pattern=r"^[a-z_]{1,20}$"), customer_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,32}$"),
               status: Literal["success", "failed"] | None = None, source: Literal["seed", "simulator", "upload", "api"] | None = None,
               min_amount: float | None = Query(None, ge=0), max_amount: float | None = Query(None, ge=0), flagged_only: bool = False,
               limit: int = Query(20000, ge=1, le=50000), db: Session = Depends(get_db)) -> Response:
    q = _filters(select(Transaction), search, risk_level, transaction_type, customer_id, status, source, min_amount, max_amount, flagged_only)
    rows = db.execute(q.order_by(Transaction.timestamp.desc()).limit(limit)).scalars().all()
    return _download(reports.transactions_csv(rows), "text/csv; charset=utf-8", "riskshield_transactions.csv")


@router.get("/reports/executive.pdf", tags=["reports"])
def report_exec(db: Session = Depends(get_db)) -> Response:
    return _download(reports.executive_report_pdf(db), "application/pdf", "riskshield_executive_report.pdf")


@router.get("/reports/risk-assessment.pdf", tags=["reports"])
def report_risk(db: Session = Depends(get_db)) -> Response:
    return _download(reports.risk_assessment_pdf(db), "application/pdf", "riskshield_risk_assessment.pdf")


@router.get("/reports/transaction/{txn_id}", tags=["reports"])
def report_txn(txn_id: str, format: Literal["pdf", "json", "md"] = "pdf", db: Session = Depends(get_db)) -> Response:
    try:
        data = reports.transaction_report_data(db, txn_id)
    except KeyError:
        raise HTTPException(404, f"Transaction {txn_id} not found")
    if format == "json":
        import json
        return _download(json.dumps(data, indent=2, default=str), "application/json", f"{txn_id}_analysis.json")
    if format == "md":
        return _download(reports.transaction_report_md(data), "text/markdown; charset=utf-8", f"{txn_id}_analysis.md")
    return _download(reports.transaction_report_pdf(data), "application/pdf", f"{txn_id}_analysis.pdf")


@router.get("/reports/investigation/{alert_id}.pdf", tags=["reports"])
def report_investigation(alert_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        return _download(reports.investigation_pdf(db, alert_id), "application/pdf", f"alert_{alert_id}_investigation.pdf")
    except KeyError:
        raise HTTPException(404, f"Alert {alert_id} not found")
