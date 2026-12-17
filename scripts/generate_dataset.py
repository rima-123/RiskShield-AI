#!/usr/bin/env python3
"""Write the reproducible SYNTHETIC dataset to data/synthetic_transactions.csv (fixed seed and anchor date)."""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.synthetic import generate_dataset  # noqa: E402

COLS = ["id", "customer_id", "timestamp", "amount", "currency", "merchant", "merchant_category", "location", "country",
        "payment_method", "beneficiary", "transaction_type", "status", "is_anomaly", "anomaly_type"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--anchor", default="2026-01-31 23:59", help="end of the dataset (UTC)")
    ap.add_argument("--out", default=str(ROOT / "data" / "synthetic_transactions.csv"))
    a = ap.parse_args()
    _, txns = generate_dataset(a.seed, datetime.strptime(a.anchor, "%Y-%m-%d %H:%M"))
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        for t in txns:
            w.writerow({**t, "beneficiary": t["beneficiary"] or "", "anomaly_type": t["anomaly_type"] or "", "timestamp": t["timestamp"].isoformat(sep=" ")})
    print(f"wrote {len(txns)} synthetic rows ({sum(t['is_anomaly'] for t in txns)} labelled anomalies) to {a.out}")


if __name__ == "__main__":
    main()
