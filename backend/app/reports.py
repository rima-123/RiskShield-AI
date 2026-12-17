"""Report generation: CSV exports and PDF/JSON/Markdown reports built from live data."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any, Iterable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from .analytics import alert_counts, dashboard, impact, risk_intelligence
from .db import Alert, Customer, Transaction
from .scoring import WEIGHT_TABLE
from .services import alert_history, txn_to_dict

DISCLAIMER = ("RiskShield AI is a financial risk management prototype using synthetic demonstration data. It is not a "
              "production-certified banking system. Risk scores are indicators, not calibrated fraud probabilities.")
NAVY, BLUE = colors.HexColor("#0b1b3a"), colors.HexColor("#1d4ed8")
LEVEL_COLORS = {"high": colors.HexColor("#dc2626"), "medium": colors.HexColor("#d97706"), "low": colors.HexColor("#059669")}

CSV_COLUMNS = ["transaction_id", "customer_id", "timestamp", "amount", "currency", "transaction_type", "merchant",
               "merchant_category", "location", "country", "payment_method", "beneficiary", "status", "risk_score",
               "risk_level", "recommended_action", "top_factors", "source", "synthetic_anomaly_label", "synthetic_anomaly_type"]


def transactions_csv(rows: Iterable[Transaction]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for t in rows:
        top = "; ".join(f"{f['label']} (+{f['points']:.0f})" for f in (t.factors or [])[:3])
        w.writerow([t.id, t.customer_id, t.timestamp.isoformat(), f"{t.amount:.2f}", t.currency, t.transaction_type, _csv_safe(t.merchant),
                    t.merchant_category, _csv_safe(t.location), _csv_safe(t.country), t.payment_method, _csv_safe(t.beneficiary or ""),
                    t.status, t.risk_score, t.risk_level, t.recommended_action, top, t.source,
                    "" if t.is_synthetic_anomaly is None else int(t.is_synthetic_anomaly), t.anomaly_type or ""])
    return buf.getvalue()


def _csv_safe(v: str) -> str:
    """Neutralise spreadsheet formula injection."""
    return "'" + v if v and v[0] in "=+-@\t\r" else v


# ----------------------------------------------------------------------------- PDF helpers
def _styles() -> dict[str, ParagraphStyle]:
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], textColor=NAVY, fontSize=20, alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=ss["Normal"], textColor=colors.HexColor("#475569"), fontSize=9, spaceAfter=10),
        "h": ParagraphStyle("h", parent=ss["Heading2"], textColor=BLUE, fontSize=12, spaceBefore=10, spaceAfter=4),
        "p": ParagraphStyle("p", parent=ss["Normal"], fontSize=9.5, leading=13),
        "small": ParagraphStyle("sm", parent=ss["Normal"], fontSize=8, textColor=colors.HexColor("#64748b"), leading=10),
    }


def _table(header: list[str], rows: list[list[Any]], widths: list[float] | None = None) -> Table:
    st = _styles()["small"]
    data = [header] + [[Paragraph(escape(str(c)), st) if isinstance(c, str) and len(c) > 28 else c for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), 8), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _build(title: str, subtitle: str, blocks: list[Any]) -> bytes:
    buf = io.BytesIO()
    st = _styles()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(15 * mm, 10 * mm, DISCLAIMER[:150])
        canvas.drawRightString(195 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
                            title=title, author="RiskShield AI")
    story = [Paragraph(escape(title), st["title"]), Paragraph(escape(subtitle), st["sub"])] + blocks + \
            [Spacer(1, 8), Paragraph(escape(DISCLAIMER), st["small"])]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _p(text: str) -> Paragraph:
    return Paragraph(escape(text), _styles()["p"])


def _h(text: str) -> Paragraph:
    return Paragraph(escape(text), _styles()["h"])


def _usd(v: float) -> str:
    return f"${v:,.2f}"


def _stamp() -> str:
    return f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC from live application data"


# ----------------------------------------------------------------------------- reports
def executive_report_pdf(db: Session) -> bytes:
    d = dashboard(db)
    k = d["kpis"]
    blocks: list[Any] = [_h("Summary"), _p(d["summary"]["text"]), _h("Key metrics (calculated from data)"),
                         _table(["Metric", "Value"], [
                             ["Transactions analyzed", f"{k['total_transactions']:,}"], ["Total value (outgoing, non-failed)", _usd(k["total_value"])],
                             ["High / Medium / Low", f"{k['high']} / {k['medium']} / {k['low']}"], ["Flagged value (Medium + High)", _usd(k["flagged_value"])],
                             ["Open exposure (unresolved alerts)", _usd(k["open_exposure"])], ["Average risk score", f"{k['avg_risk_score']:.1f}"],
                             ["Active alerts", str(k["active_alerts"])], ["Review resolution rate", f"{k['resolution_rate']}%"]], [90 * mm, 60 * mm]),
                         _h("Most common risk factors"),
                         _table(["Factor", "Flagged txns", "Avg points"], [[f["label"], f["count"], f["avg_points"]] for f in d["top_factors"]], [90 * mm, 30 * mm, 30 * mm]),
                         _h("Last 7 days"),
                         _table(["Date", "Transactions", "Flagged", "High", "Avg score"],
                                [[x["date"], x["transactions"], x["flagged"], x["high"], x["avg_score"]] for x in d["trend"][-7:]])]
    top = db.execute(select(Transaction).where(Transaction.risk_level == "high").order_by(Transaction.timestamp.desc()).limit(8)).scalars().all()
    blocks += [_h("Most recent high-risk transactions"),
               _table(["ID", "Customer", "Amount", "Score", "Action"], [[t.id, t.customer_id, _usd(t.amount), f"{t.risk_score:.0f}", t.recommended_action] for t in top])]
    blocks += [_h("Definitions"), _p("Flagged value is exposure under review. It is NOT confirmed fraud and NOT a measure of prevented loss.")]
    return _build("Executive Risk Report", _stamp(), blocks)


def risk_assessment_pdf(db: Session) -> bytes:
    ri = risk_intelligence(db)
    im = impact(db)
    blocks: list[Any] = [_h("Methodology"), _p("Score (0-100) = rule points from documented business rules + 0.25 x Isolation Forest anomaly score. "
                                               "0-29 Low, 30-69 Medium, 70-100 High. Scores are risk indicators for prioritising review, not calibrated fraud probabilities."),
                         _table(["Factor", "Weighting"], [[k, v] for k, v in WEIGHT_TABLE.items()], [45 * mm, 125 * mm]),
                         _h("Factor frequency (flagged transactions)"),
                         _table(["Factor", "Count", "Share of flagged", "Avg points"], [[f["label"], f["count"], f"{f['share_of_flagged']}%", f["avg_points"]] for f in ri["factors"]]),
                         _h("Risk by merchant category"),
                         _table(["Category", "Transactions", "Flagged", "Avg score"], [[c["category"], c["transactions"], c["flagged"], c["avg_score"]] for c in ri["by_category"]]),
                         _h("Customers with most flagged transactions"),
                         _table(["Customer", "Name", "Txns", "Flagged", "High", "Avg score"], [[c["customer_id"], c["name"], c["transactions"], c["flagged"], c["high"], c["avg_score"]] for c in ri["top_customers"]]),
                         _h("Financial impact metrics"),
                         _table(["Metric", "Value", "Type"], [[m["label"], _usd(m["value"]) if m["unit"] == "usd" else f"{m['value']} {m['unit']}", m["type"]] for m in im["metrics"]], [85 * mm, 45 * mm, 30 * mm])]
    ev = ri.get("evaluation")
    if ev:
        blocks += [_h("Held-out evaluation (synthetic data)"),
                   _table(["System", "Precision", "Recall", "F1", "FPR", "ROC-AUC", "PR-AUC"],
                          [[r["name"], r["precision"], r["recall"], r["f1"], r["fpr"], r.get("roc_auc", ""), r.get("pr_auc", "")] for r in ev.get("systems", [])]),
                   _p("Measured on a time-ordered held-out test split of synthetic data. Real-world performance will differ.")]
    return _build("Risk Assessment Report", _stamp(), blocks)


def transaction_report_data(db: Session, txn_id: str) -> dict[str, Any]:
    t = db.get(Transaction, txn_id)
    if t is None:
        raise KeyError(txn_id)
    c = db.get(Customer, t.customer_id)
    a = db.execute(select(Alert).where(Alert.transaction_id == t.id)).scalar_one_or_none()
    return {"transaction": txn_to_dict(t, detail=True), "customer": {"id": c.id, "name": c.name, "home": f"{c.home_city}, {c.home_country}"} if c else None,
            "alert": {"id": a.id, "status": a.status, "severity": a.severity, "resolution": a.resolution} if a else None,
            "disclaimer": DISCLAIMER, "generated_at": datetime.utcnow().isoformat()}


def transaction_report_md(data: dict[str, Any]) -> str:
    t = data["transaction"]
    lines = [f"# Transaction Analysis Report: {t['id']}", "", f"*{DISCLAIMER}*", "",
             f"- Customer: {t['customer_id']}", f"- Amount: ${t['amount']:,.2f} {t['currency']} ({t['transaction_type']})",
             f"- When / where: {t['timestamp']} / {t['location']}, {t['country']}", f"- Merchant: {t['merchant']}",
             f"- **Risk score: {t['risk_score']} ({str(t['risk_level']).upper()})**", f"- Recommended action: {t['recommended_action']}", "",
             "## Explanation", t["explanation"] or "", "", "## Factors"]
    lines += [f"- {f['label']}: +{f['points']} pts. {f['evidence']}" for f in t["factors"]]
    cf = (t["analysis"] or {}).get("counterfactuals", {}).get("changes", [])
    if cf:
        lines += ["", "## Counterfactuals"] + [f"- {c['change']}: ~{c['new_score']} ({c['new_level']})" for c in cf]
    lines += ["", "## Limitations"] + [f"- {x}" for x in (t["analysis"] or {}).get("limitations", [])]
    return "\n".join(lines) + "\n"


def transaction_report_pdf(data: dict[str, Any]) -> bytes:
    t = data["transaction"]
    blocks: list[Any] = [_table(["Field", "Value"], [
        ["Customer", f"{t['customer_id']}" + (f" ({data['customer']['name']})" if data["customer"] else "")],
        ["Amount", f"{_usd(t['amount'])} {t['currency']} ({t['transaction_type']})"], ["Time", t["timestamp"]],
        ["Merchant / location", f"{t['merchant']} / {t['location']}, {t['country']}"], ["Beneficiary", t["beneficiary"] or "n/a"],
        ["Risk score", f"{t['risk_score']} ({str(t['risk_level']).upper()})"], ["Recommended action", t["recommended_action"]]], [45 * mm, 125 * mm]),
        _h("Explanation"), _p(t["explanation"] or ""), _h("Risk factors"),
        _table(["Factor", "Points", "Evidence"], [[f["label"], f["points"], f["evidence"]] for f in t["factors"]], [50 * mm, 15 * mm, 105 * mm])]
    cf = (t["analysis"] or {}).get("counterfactuals", {})
    if cf.get("changes"):
        blocks += [_h("What would change the outcome"), _table(["Change", "New score", "Level"], [[c["change"], c["new_score"], c["new_level"]] for c in cf["changes"]], [100 * mm, 30 * mm, 30 * mm])]
    blocks += [_h("Limitations")] + [_p("- " + x) for x in (t["analysis"] or {}).get("limitations", [])]
    return _build(f"Transaction Analysis Report: {t['id']}", _stamp(), blocks)


def investigation_pdf(db: Session, alert_id: int) -> bytes:
    a = db.get(Alert, alert_id)
    if a is None:
        raise KeyError(alert_id)
    data = transaction_report_data(db, a.transaction_id)
    t = data["transaction"]
    blocks: list[Any] = [_h("Case"), _table(["Field", "Value"], [
        ["Alert", f"#{a.id}"], ["Severity", a.severity.upper()], ["Status", a.status], ["Decision", a.resolution or "pending"],
        ["Resolved by", a.resolved_by or "n/a"], ["Created", a.created_at.isoformat()], ["Recommended action", a.recommended_action]], [45 * mm, 125 * mm]),
        _h("Transaction"), _p(f"{t['id']} | {t['customer_id']} | {_usd(t['amount'])} {t['transaction_type']} at {t['merchant']} ({t['location']}, {t['country']}) | score {t['risk_score']}"),
        _h("Why it was flagged"), _p(t["explanation"] or ""),
        _table(["Factor", "Points"], [[f["label"], f["points"]] for f in t["factors"]], [120 * mm, 30 * mm]), _h("Investigation notes")]
    blocks += [_p(f"[{n.created_at:%Y-%m-%d %H:%M}] {n.author}: {n.note}") for n in a.notes] or [_p("No notes recorded.")]
    blocks += [_h("Audit history"), _table(["Time", "Actor", "Action"], [[h["timestamp"][:19], h["actor"], h["action"]] for h in alert_history(db, a)], [45 * mm, 50 * mm, 75 * mm])]
    return _build(f"Investigation Summary: Alert #{a.id}", _stamp(), blocks)
