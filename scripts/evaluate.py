#!/usr/bin/env python3
"""Reproducible evaluation of the RiskShield AI detection engine on SYNTHETIC data.

Protocol (no data leakage):
  * Dataset: fixed seed + fixed anchor date -> identical data on every run.
  * Chronological split by transaction time: 50% TRAIN | 20% VALIDATION | 30% TEST.
  * The Isolation Forest and its score calibration are fitted on TRAIN features only, without labels.
  * Behavioural features for every row use only that customer's strictly-earlier history.
  * Rule weights are fixed a priori (documented in docs/SCORING.md). Where a system needs a decision threshold
    that the product does not define (Isolation-Forest-only), it is chosen on VALIDATION and applied once to TEST.
  * TEST is evaluated once, after all choices are fixed.

Systems compared on the TEST split:
  1. Static rule baseline : flag if amount > 3x customer's typical amount for that type OR amount >= $5,000
  2. Isolation Forest only: calibrated ML score, threshold chosen on validation (max F1)
  3. Rules only           : transparent rule points (score >= 30 = Medium or higher)
  4. Hybrid (product)     : rules + 0.25 x Isolation Forest, flagged at >= 30 (Medium+) and at >= 70 (High)

Usage:  python scripts/evaluate.py [--seed 42] [--out docs]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.batch import featurize, fit_model  # noqa: E402
from app.features import to_vector  # noqa: E402
from app.scoring import combine  # noqa: E402
from app.synthetic import generate_dataset  # noqa: E402

ANCHOR = datetime(2026, 1, 31, 23, 59)


def confusion(y: np.ndarray, p: np.ndarray) -> dict[str, int]:
    return {"tp": int(((y == 1) & (p == 1)).sum()), "fp": int(((y == 0) & (p == 1)).sum()),
            "tn": int(((y == 0) & (p == 0)).sum()), "fn": int(((y == 1) & (p == 0)).sum())}


def prf(c: dict[str, int]) -> dict[str, float]:
    p = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 0.0
    r = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    fpr = c["fp"] / (c["fp"] + c["tn"]) if c["fp"] + c["tn"] else 0.0
    return {"precision": p, "recall": r, "f1": f1, "fpr": fpr}


def best_f1_threshold(y: np.ndarray, s: np.ndarray) -> float:
    best, thr = -1.0, 50.0
    for t in np.unique(np.round(s, 1)):
        f = prf(confusion(y, (s >= t).astype(int)))["f1"]
        if f > best:
            best, thr = f, float(t)
    return thr


def bootstrap_f1_ci(y: np.ndarray, p: np.ndarray, n: int = 500, seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        vals.append(prf(confusion(y[idx], p[idx]))["f1"])
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def row(name: str, y: np.ndarray, pred: np.ndarray, score: np.ndarray | None, threshold: str) -> dict:
    c = confusion(y, pred)
    m = prf(c)
    lo, hi = bootstrap_f1_ci(y, pred)
    sc = score if score is not None else pred.astype(float)
    return {"name": name, "threshold": threshold, **{k: round(v, 3) for k, v in m.items()}, **c,
            "flagged": int(pred.sum()), "f1_ci95": [round(lo, 3), round(hi, 3)],
            "roc_auc": round(float(roc_auc_score(y, sc)), 3), "pr_auc": round(float(average_precision_score(y, sc)), 3),
            "auc_note": "AUC of a binary decision (single operating point)" if score is None else "AUC of the continuous score"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(ROOT / "docs"))
    args = ap.parse_args()

    customers, txns = generate_dataset(seed=args.seed, anchor=ANCHOR, n_customers=120, n_days=90)
    feats, _ = featurize(customers, txns)
    n = len(txns)
    a, b = int(n * 0.5), int(n * 0.7)
    y_all = np.array([int(t["is_anomaly"]) for t in txns])

    model = fit_model(feats, a)  # TRAIN only, unsupervised
    ml = np.array(model.ml_scores([to_vector(f) for f in feats]))
    res = [combine(f, m) for f, m in zip(feats, ml)]
    hybrid = np.array([r["score"] for r in res])
    rules = np.array([r["rule_points"] for r in res])
    base_flag = np.array([int(f["is_debit"] and (f["ratio"] > 3.0 or f["amount"] >= 5000)) for f in feats])

    thr_ml = best_f1_threshold(y_all[a:b], ml[a:b])  # validation only
    sl = slice(b, n)
    y = y_all[sl]
    systems = [
        row("Static rule baseline", y, base_flag[sl], None, "amount > 3x typical OR >= $5,000"),
        row("Isolation Forest only", y, (ml[sl] >= thr_ml).astype(int), ml[sl], f"ML score >= {thr_ml:.1f} (chosen on validation)"),
        row("Rules only (transparent)", y, (rules[sl] >= 30).astype(int), rules[sl], "rule points >= 30"),
        row("Hybrid >= 30 (Medium+)", y, (hybrid[sl] >= 30).astype(int), hybrid[sl], "score >= 30"),
        row("Hybrid >= 70 (High only)", y, (hybrid[sl] >= 70).astype(int), hybrid[sl], "score >= 70"),
    ]
    flagged = hybrid[sl] >= 30
    by_type = {}
    for k in sorted({t["anomaly_type"] for t in txns if t["anomaly_type"]}):
        idx = [i for i in range(b, n) if txns[i]["anomaly_type"] == k]
        by_type[k] = {"count": len(idx), "recall_at_30": round(float(np.mean([hybrid[i] >= 30 for i in idx])), 3) if idx else None,
                      "recall_at_70": round(float(np.mean([hybrid[i] >= 70 for i in idx])), 3) if idx else None}
    out = {
        "config": {"seed": args.seed, "anchor": ANCHOR.isoformat(), "total_transactions": n, "anomalies_total": int(y_all.sum()),
                   "split": {"train": a, "validation": b - a, "test": n - b},
                   "test_positives": int(y.sum()), "test_negatives": int((y == 0).sum()), "ml_threshold_chosen_on_validation": thr_ml,
                   "train_until": txns[a - 1]["timestamp"].isoformat(), "test_from": txns[b]["timestamp"].isoformat()},
        "systems": systems, "hybrid_recall_by_anomaly_type_test": by_type,
        "limitations": [
            "Synthetic data: anomalies were injected by the same author who designed the features, so absolute numbers are optimistic versus real fraud.",
            "A deliberately subtle share of injected anomalies resembles normal behaviour, so recall below 100% is expected and intended.",
            "Anomalies come in correlated events (bursts, takeover sequences); bootstrap intervals treat rows as independent and are therefore too narrow.",
            "The Isolation Forest is unsupervised, so it cannot learn real fraud patterns that are not unusual; fraud that looks normal is missed.",
            "Precision depends strongly on the injected anomaly rate (about 4%); real-world prevalence is usually far lower, which lowers precision.",
            "Rule weights were set by hand; a small review (z-score gate, ML weight) used the validation split only.",
        ],
    }
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evaluation_results.json").write_text(json.dumps(out, indent=2) + "\n")

    c = out["config"]
    md = ["# Evaluation results (synthetic data)", "",
          "Generated by `python scripts/evaluate.py`. Deterministic: seed " + str(c["seed"]) + f", anchor {c['anchor']}.", "",
          f"- Transactions: {c['total_transactions']:,} ({c['anomalies_total']} injected anomalies)",
          f"- Split (chronological): train {c['split']['train']:,} | validation {c['split']['validation']:,} | test {c['split']['test']:,}",
          f"- TEST set: {c['test_positives']} anomalous, {c['test_negatives']:,} normal rows (from {c['test_from'][:10]})", "",
          "| System | Threshold | Precision | Recall | F1 (95% CI) | FPR | ROC-AUC | PR-AUC | TP | FP | TN | FN |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in systems:
        md.append(f"| {s['name']} | {s['threshold']} | {s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} ({s['f1_ci95'][0]:.2f}-{s['f1_ci95'][1]:.2f}) | "
                  f"{s['fpr']:.3f} | {s['roc_auc']:.3f} | {s['pr_auc']:.3f} | {s['tp']} | {s['fp']} | {s['tn']} | {s['fn']} |")
    md += ["", "ROC-AUC / PR-AUC for the static baseline are computed from its binary decision (one operating point), so they are not comparable to the score-based systems.", "",
           "## Hybrid recall by injected anomaly type (test split)", "", "| Type | Count | Recall at >=30 | Recall at >=70 |", "|---|---|---|---|"]
    md += [f"| {k} | {v['count']} | {v['recall_at_30']} | {v['recall_at_70']} |" for k, v in by_type.items()]
    md += ["", "## Limitations", ""] + [f"- {x}" for x in out["limitations"]]
    (out_dir / "EVALUATION.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
