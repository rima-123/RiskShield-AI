"""Test configuration: isolated temp database + model, no LLM keys, auto-seeded synthetic data."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="riskshield-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["MODEL_PATH"] = f"{_tmp}/model.joblib"
os.environ["AUTO_SEED"] = "true"
os.environ["DEMO_SEED"] = "42"
os.environ["LLM_PROVIDER"] = "none"
for k in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def profile():
    """A customer with 30 ordinary purchases and a known beneficiary."""
    from datetime import datetime, timedelta
    from app.features import Profile
    p = Profile("Austin", "United States")
    t0 = datetime(2026, 1, 1, 12, 0)
    for i in range(30):
        p.update({"timestamp": t0 + timedelta(days=i, minutes=i), "amount": 50.0 + (i % 5) * 5, "merchant": "FreshNest Market",
                  "merchant_category": "groceries", "location": "Austin", "country": "United States", "beneficiary": None,
                  "transaction_type": "purchase", "status": "success"})
    for i in range(5):
        p.update({"timestamp": t0 + timedelta(days=i * 6, hours=3), "amount": 300.0 + i * 20, "merchant": "Bank Transfer",
                  "merchant_category": "transfer", "location": "Austin", "country": "United States", "beneficiary": "BEN-1001",
                  "transaction_type": "transfer", "status": "success"})
    return p


def make_txn(**kw):
    from datetime import datetime
    base = {"id": "T", "customer_id": "C", "amount": 55.0, "timestamp": datetime(2026, 2, 10, 13, 0), "merchant": "FreshNest Market",
            "merchant_category": "groceries", "location": "Austin", "country": "United States", "beneficiary": None,
            "transaction_type": "purchase", "status": "success"}
    base.update(kw)
    return base
