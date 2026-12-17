from datetime import datetime

from app.synthetic import generate_dataset

A = datetime(2026, 1, 31, 23, 59)


def test_reproducible():
    c1, t1 = generate_dataset(seed=7, anchor=A)
    c2, t2 = generate_dataset(seed=7, anchor=A)
    assert c1 == c2 and t1 == t2


def test_seed_changes_data():
    _, t1 = generate_dataset(seed=1, anchor=A)
    _, t2 = generate_dataset(seed=2, anchor=A)
    assert t1 != t2


def test_size_labels_and_fields():
    c, t = generate_dataset(seed=42, anchor=A)
    assert 5000 <= len(t) <= 10000 and len(c) == 120
    anomalies = [x for x in t if x["is_anomaly"]]
    assert 0.02 < len(anomalies) / len(t) < 0.08
    assert {"large_transfer", "rapid_burst", "new_beneficiary_large", "international_unusual", "late_night", "account_takeover"} <= {x["anomaly_type"] for x in anomalies}
    need = {"id", "customer_id", "amount", "timestamp", "merchant", "location", "payment_method", "beneficiary", "transaction_type", "is_anomaly"}
    assert need <= set(t[0])
    assert all(x["amount"] > 0 for x in t)
    assert [x["timestamp"] for x in t] == sorted(x["timestamp"] for x in t)
    assert len({x["id"] for x in t}) == len(t)
