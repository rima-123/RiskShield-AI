"""Live simulator scenarios."""
import pytest

IDS = ["normal_grocery", "regular_salary", "unusual_large_transfer", "rapid_transactions", "new_beneficiary_large",
       "unusual_international", "late_night", "account_takeover"]


def test_scenario_catalogue(client):
    sc = client.get("/api/simulator/scenarios").json()["scenarios"]
    assert [s["id"] for s in sc][:8] == IDS and sc[-1]["id"] == "custom"


@pytest.mark.parametrize("sid", IDS)
def test_every_scenario_runs_full_pipeline(client, sid):
    r = client.post("/api/simulator/run", json={"scenario": sid})
    assert r.status_code == 200
    j = r.json()
    assert j["runs"] and all(len(x["agent_run"]["steps"]) == 4 for x in j["runs"])
    assert all(x["transaction"]["source"] == "simulator" for x in j["runs"])


def test_expected_risk_ordering(client):
    def last(sid):
        return client.post("/api/simulator/run", json={"scenario": sid}).json()["runs"][-1]["transaction"]
    assert last("normal_grocery")["risk_level"] == "low"
    assert last("regular_salary")["risk_level"] == "low"
    ato = last("account_takeover")
    assert ato["risk_level"] == "high" and ato["recommended_action"] == "temporary_hold"
    assert last("unusual_large_transfer")["risk_score"] > last("normal_grocery")["risk_score"]


def test_multi_transaction_scenarios(client):
    assert len(client.post("/api/simulator/run", json={"scenario": "rapid_transactions"}).json()["runs"]) == 6
    ato = client.post("/api/simulator/run", json={"scenario": "account_takeover"}).json()["runs"]
    assert len(ato) == 4 and [x["transaction"]["status"] for x in ato] == ["failed", "failed", "failed", "success"]


def test_overrides_and_custom_scenario(client):
    r = client.post("/api/simulator/run", json={"scenario": "custom", "customer_id": "CUST-0010",
                                                "overrides": {"amount": 12345.67, "merchant": "Test Merchant", "location": "Lagos", "country": "Nigeria",
                                                              "transaction_type": "transfer", "beneficiary": "BEN-CUSTOM"}})
    t = r.json()["runs"][0]["transaction"]
    assert r.json()["customer"]["id"] == "CUST-0010"
    assert t["amount"] == 12345.67 and t["merchant"] == "Test Merchant" and t["beneficiary"] == "BEN-CUSTOM" and t["risk_score"] > 30


def test_simulator_errors(client):
    assert client.post("/api/simulator/run", json={"scenario": "does_not_exist"}).status_code == 422
    assert client.post("/api/simulator/run", json={"scenario": "normal_grocery", "customer_id": "NOPE"}).status_code == 404
    assert client.post("/api/simulator/run", json={"scenario": "custom", "overrides": {"amount": -5}}).status_code == 422
    assert client.post("/api/simulator/run", json={"scenario": "BAD SCENARIO!"}).status_code == 422
