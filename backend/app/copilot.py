"""AI Risk Copilot.

Always works offline: a deterministic intent router queries the real database and writes grounded answers.
If an LLM key is configured, the same facts are passed to the LLM for a more fluent answer and the
response is labelled source="llm". Otherwise it is labelled source="local".
"""
from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import llm
from .analytics import EXPOSURE, alert_counts, counts_by_level, factor_frequency, local_summary, open_exposure, reference_time
from .db import Alert, Customer, Transaction
from .services import txn_to_dict

CONTROLS = {
    "new_beneficiary": "Add a cooling-off period or call-back verification for first-time beneficiaries above a set amount.",
    "large_new_beneficiary": "Add a cooling-off period or call-back verification for first-time beneficiaries above a set amount.",
    "amount_deviation": "Use dynamic per-customer limits and require step-up authentication above them.",
    "burst": "Apply velocity limits (for example a maximum number of payments per 10 minutes) with a temporary soft block.",
    "international": "Offer travel notices and require step-up authentication the first time a foreign country is used.",
    "unusual_location": "Challenge payments from locations never seen for the customer when combined with other signals.",
    "failed_attempts": "Challenge or temporarily lock after repeated failures and notify the customer through a verified channel.",
    "risky_merchant": "Apply enhanced checks to crypto, gambling, gift-card and remittance payments for customers who do not normally use them.",
    "odd_timing": "Confirm high-value overnight payments for customers with no night-time history.",
    "ml_anomaly": "Review model-only alerts for emerging patterns and retrain the anomaly model periodically.",
    "new_category": "Treat a brand-new spending category as a weak signal only; combine with other factors.",
}
SUGGESTIONS = ["Which transactions are the riskiest today?", "How much transaction value is currently at risk?",
               "What are the most common risk factors?", "Summarize today's financial risk activity.",
               "What preventive actions are recommended?", "Why was the latest high-risk transaction flagged?"]


def _money(v: float) -> str:
    return f"${v:,.2f}"


def _txn_line(t: Transaction) -> str:
    return (f"{t.id} | {t.customer_id} | {_money(t.amount)} {t.transaction_type.replace('_', ' ')} at {t.merchant} "
            f"({t.location}) | score {t.risk_score:.0f} {t.risk_level.upper()}")


def _explain(db: Session, t: Transaction) -> tuple[str, dict[str, Any]]:
    facs = t.factors or []
    lines = [f"{t.id} ({_money(t.amount)} {t.transaction_type.replace('_', ' ')} by {t.customer_id}) scored {t.risk_score:.0f}/100 ({t.risk_level.upper()}).",
             t.explanation or "", ""]
    if facs:
        lines.append("Contributing factors:")
        lines += [f"- {f['label']}: +{f['points']:.0f} pts. {f['evidence']}" for f in facs]
    cf = (t.analysis or {}).get("counterfactuals", {}).get("changes", [])
    if cf:
        lines += ["", "What would change the outcome:"] + [f"- {c['change']}: score would be about {c['new_score']:.0f} ({c['new_level']})." for c in cf[:3]]
    act = (t.analysis or {}).get("action", {})
    if act:
        lines += ["", f"Recommended action: {act.get('label')} {'(human approval required)' if act.get('requires_human_approval') else ''}".strip()]
    return "\n".join(lines).strip(), {"transaction": txn_to_dict(t, detail=True)}


def _local(db: Session, q: str, transaction_id: str | None) -> dict[str, Any]:
    ql = q.lower()
    ref = reference_time(db)
    since = (ref - timedelta(hours=24)) if ref else None
    m = re.search(r"txn-\d{4,8}", ql)
    tid = m.group(0).upper() if m else None
    cm = re.search(r"cust-\d{4}", ql)

    if tid or (transaction_id and re.search(r"why|explain|flag|this|detail|reason", ql)):
        t = db.get(Transaction, tid or transaction_id)
        if t is None:
            return {"intent": "explain_transaction", "answer": f"I could not find transaction {tid or transaction_id}.", "data": {}}
        text, data = _explain(db, t)
        return {"intent": "explain_transaction", "answer": text, "data": data}
    if cm:
        cid = cm.group(0).upper()
        c = db.get(Customer, cid)
        if c is None:
            return {"intent": "customer", "answer": f"Customer {cid} was not found.", "data": {}}
        n, fl, hi, avg = db.execute(select(func.count(), func.sum(Transaction.risk_score >= 30), func.sum(Transaction.risk_score >= 70),
                                           func.avg(Transaction.risk_score)).where(Transaction.customer_id == cid)).one()
        worst = db.execute(select(Transaction).where(Transaction.customer_id == cid).order_by(Transaction.risk_score.desc()).limit(3)).scalars().all()
        ans = (f"{c.name} ({cid}, {c.segment.replace('_', ' ')}, {c.home_city}, {c.home_country}) has {n} transactions: {int(fl or 0)} flagged, "
               f"{int(hi or 0)} high risk, average score {float(avg or 0):.1f}.\nHighest-risk transactions:\n" + "\n".join("- " + _txn_line(t) for t in worst))
        return {"intent": "customer", "answer": ans, "data": {"customer_id": cid, "flagged": int(fl or 0)}}
    if re.search(r"riskiest|highest|most risky|top risk|worst", ql) or (re.search(r"which transactions", ql) and "risk" in ql):
        scope_all = bool(re.search(r"all time|overall|ever", ql))
        qq = select(Transaction).where(Transaction.risk_score.is_not(None))
        if since and not scope_all:
            qq = qq.where(Transaction.timestamp >= since)
        rows = db.execute(qq.order_by(Transaction.risk_score.desc(), Transaction.timestamp.desc()).limit(5)).scalars().all()
        label = "overall" if scope_all or not since else f"in the latest 24 hours of data (to {ref:%Y-%m-%d %H:%M})"
        ans = f"Riskiest transactions {label}:\n" + "\n".join(f"{i}. {_txn_line(t)}" for i, t in enumerate(rows, 1))
        ans += "\n\nAsk 'Why was TXN-XXXXXX flagged?' for the full explanation."
        return {"intent": "riskiest", "answer": ans, "data": {"transactions": [txn_to_dict(t) for t in rows]}}
    if re.search(r"value at risk|at risk|exposure|how much", ql):
        lv = counts_by_level(db, since)
        exp = open_exposure(db)
        al = alert_counts(db)
        ans = (f"Open exposure (flagged transactions with unresolved alerts): {_money(exp['total'])} "
               f"({_money(exp['high'])} high severity, {_money(exp['medium'])} medium).\n"
               f"Latest 24h: {_money(lv['values']['high'] + lv['values']['medium'])} flagged across {lv['counts']['high'] + lv['counts']['medium']} transactions "
               f"({_money(lv['values']['high'])} high risk).\n{al['active']} alerts are open. "
               "Note: this is exposure under review, not confirmed fraud loss.")
        return {"intent": "value_at_risk", "answer": ans, "data": {"open_exposure": exp, "latest_24h": lv}}
    if re.search(r"common|frequent|risk factors|factors", ql):
        fr = factor_frequency(db, None, 6)
        ans = "Most common risk factors across flagged transactions:\n" + "\n".join(
            f"{i}. {f['label']}: in {f['count']} flagged transactions ({f['share_of_flagged']}%), average +{f['avg_points']} points" for i, f in enumerate(fr, 1))
        return {"intent": "risk_factors", "answer": ans, "data": {"factors": fr}}
    if re.search(r"prevent|recommend|mitigat|control|what should|actions?", ql) and not re.search(r"summar", ql):
        fr = factor_frequency(db, None, 5)
        al = alert_counts(db)
        lines = [f"Work the {al['open_by_severity']['high']} open high-severity alerts first; they need a human decision before any hold is applied."]
        seen: set[str] = set()
        for f in fr:
            c = CONTROLS.get(f["key"])
            if c and c not in seen:
                seen.add(c)
                lines.append(f"{f['label']} ({f['count']} flagged): {c}")
        return {"intent": "preventive_actions", "answer": "Recommended preventive actions (driven by the current factor mix):\n" + "\n".join(f"- {x}" for x in lines),
                "data": {"factors": fr}}
    if re.search(r"alert|queue|pending|open case|cases", ql):
        al = alert_counts(db)
        ans = (f"{al['total']} alerts in total: {al['by_status']['pending']} pending, {al['by_status']['investigating']} investigating, "
               f"{al['by_status']['resolved']} resolved (resolution rate {al['resolution_rate']}%). Open alerts: {al['open_by_severity']['high']} high, {al['open_by_severity']['medium']} medium.")
        return {"intent": "alerts", "answer": ans, "data": al}
    if re.search(r"summar|overview|today|digest|brief|status", ql):
        return {"intent": "summary", "answer": local_summary(db), "data": {}}
    return {"intent": "help", "answer": ("I can answer from the live application data. Try asking:\n" + "\n".join("- " + s for s in SUGGESTIONS) +
                                         "\n- Why was TXN-000123 flagged?\n- Tell me about CUST-0007"), "data": {}}


def answer(db: Session, question: str, transaction_id: str | None = None) -> dict[str, Any]:
    res = _local(db, question, transaction_id)
    res["source"], res["llm_fallback"] = "local", False
    res["suggestions"] = SUGGESTIONS
    if llm.available():
        facts = json.dumps({"question": question, "intent": res["intent"], "grounded_answer": res["answer"]}, default=str)[:6000]
        text = llm.complete(f"{facts}\n\nAnswer the analyst's question using only the grounded_answer facts above. Keep numbers exact.")
        if text:
            res["answer"], res["source"] = text, "llm"
        else:
            res["llm_fallback"] = True
    return res
