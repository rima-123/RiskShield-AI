"""API integration tests (real FastAPI app, real SQLite, auto-seeded synthetic data)."""
import io

import pytest

PAYLOAD = {"customer_id": "CUST-0003", "amount": 42.5, "merchant": "FreshNest Market", "merchant_category": "groceries",
           "location": "Austin", "country": "United States", "transaction_type": "purchase"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ok" and j["transactions"] > 5000 and j["model_loaded"] is True and j["llm"] == "none"


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/api/dashboard", "/api/transactions", "/api/risk/score", "/api/agents/run", "/api/alerts", "/api/copilot",
              "/api/whatif", "/api/transactions/upload", "/api/reports/transactions.csv", "/api/health", "/api/simulator/run"]:
        assert p in paths, p


def test_dashboard_values_are_computed_from_data(client):
    d = client.get("/api/dashboard").json()
    k = d["kpis"]
    assert k["high"] + k["medium"] + k["low"] == k["total_transactions"]
    tx = client.get("/api/transactions?page_size=1").json()
    assert tx["total"] == k["total_transactions"]
    assert client.get("/api/transactions?risk_level=high&page_size=1").json()["total"] == k["high"]
    assert 0 <= k["avg_risk_score"] <= 100 and k["flagged_value"] >= k["high_value"] >= 0
    assert len(d["trend"]) > 20 and d["summary"]["source"] == "local" and d["distribution"]
    assert "NOT confirmed fraud" in d["definitions"]["flagged_value"]


def test_transaction_list_filters_sort_pagination(client):
    r = client.get("/api/transactions?page=2&page_size=10&sort=risk_score&order=desc").json()
    assert r["page"] == 2 and len(r["items"]) == 10
    top = client.get("/api/transactions?page_size=5&sort=risk_score&order=desc").json()["items"]
    assert [x["risk_score"] for x in top] == sorted((x["risk_score"] for x in top), reverse=True)
    f = client.get("/api/transactions?flagged_only=true&transaction_type=transfer&page_size=50").json()
    assert all(x["risk_score"] >= 30 and x["transaction_type"] == "transfer" for x in f["items"])
    s = client.get("/api/transactions?search=CUST-0003&page_size=200").json()
    assert s["total"] > 0 and all(x["customer_id"] == "CUST-0003" for x in s["items"])
    assert client.get("/api/transactions?search=%25%25%25").json()["total"] == 0  # LIKE wildcards are escaped
    assert client.get("/api/transactions?page_size=0").status_code == 422
    assert client.get("/api/transactions?risk_level=critical").status_code == 422


def test_sql_injection_is_inert(client):
    r = client.get("/api/transactions", params={"search": "'; DROP TABLE transactions; --"})
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/health").json()["transactions"] > 5000


def test_transaction_detail_and_404(client):
    item = client.get("/api/transactions?flagged_only=true&page_size=1").json()["items"][0]
    d = client.get(f"/api/transactions/{item['id']}").json()
    t = d["transaction"]
    assert t["factors"] and t["explanation"] and d["customer"] and d["alert"] and d["agent_run"]["steps"]
    assert all({"label", "points", "evidence"} <= set(f) for f in t["factors"])
    assert client.get("/api/transactions/NOPE-1").status_code == 404


def test_create_transaction_runs_pipeline_and_creates_alert(client):
    body = dict(PAYLOAD, amount=15000, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-ZZZ",
                location="Lagos", country="Nigeria")
    r = client.post("/api/transactions", json=body)
    assert r.status_code == 201
    j = r.json()
    assert j["transaction"]["risk_level"] in ("medium", "high")
    assert [s["agent"] for s in j["agent_run"]["steps"]][0] == "Detection Agent" and len(j["agent_run"]["steps"]) == 4
    assert j["alert"] and j["alert"]["status"] == "pending"
    assert j["action"]["requires_human_approval"] is True
    assert client.get(f"/api/transactions/{j['transaction']['id']}").status_code == 200


def test_low_risk_transaction_creates_no_alert(client):
    home = client.get("/api/customers?search=CUST-0003").json()[0]
    ok = dict(PAYLOAD, location=home["home_city"], country=home["home_country"], amount=20)
    r = client.post("/api/transactions", json=ok).json()
    assert r["transaction"]["risk_level"] == "low" and r["alert"] is None and r["action"]["action"] == "approve"


@pytest.mark.parametrize("patch", [
    {"amount": -1}, {"amount": 0}, {"amount": 10**9}, {"amount": "abc"}, {"transaction_type": "refund"}, {"customer_id": "bad id!"},
    {"merchant": ""}, {"merchant": "x" * 500}, {"merchant": "<script>alert(1)</script>"}, {"currency": "dollars"},
    {"payment_method": "crypto"}, {"timestamp": "2999-01-01T00:00:00"}, {"unknown_field": 1}, {"merchant_category": "Has Spaces"},
])
def test_input_validation_rejects(client, patch):
    assert client.post("/api/transactions", json={**PAYLOAD, **patch}).status_code == 422


def test_missing_fields_and_unknown_customer(client):
    assert client.post("/api/transactions", json={"amount": 5}).status_code == 422
    r = client.post("/api/transactions", json={**PAYLOAD, "customer_id": "CUST-9999"})
    assert r.status_code == 404 and "not found" in r.json()["detail"]


def test_score_only_does_not_persist(client):
    before = client.get("/api/health").json()["transactions"]
    r = client.post("/api/risk/score", json=dict(PAYLOAD, amount=5000, transaction_type="transfer", beneficiary="BEN-Q"))
    assert r.status_code == 200 and r.json()["persisted"] is False and 0 <= r.json()["score"] <= 100
    assert client.get("/api/health").json()["transactions"] == before


def test_agents_run_endpoint(client):
    r = client.post("/api/agents/run", json={"transaction": PAYLOAD})
    assert r.status_code == 200 and len(r.json()["agent_run"]["steps"]) == 4
    tid = r.json()["transaction"]["id"]
    assert client.post("/api/agents/run", json={"transaction_id": tid}).json()["agent_run"]["trigger"] == "reanalysis"
    assert client.post("/api/agents/run", json={}).status_code == 422
    assert client.post("/api/agents/run", json={"transaction_id": "NOPE"}).status_code == 404
    info = client.get("/api/agents/info").json()
    assert [a["name"] for a in info["agents"]] == ["Detection Agent", "Risk Assessment Agent", "Explanation Agent", "Response Agent"]
    runs = client.get("/api/agents/runs?limit=3").json()
    assert len(runs) == 3 and client.get(f"/api/agents/runs/{runs[0]['id']}").status_code == 200


def test_alert_case_workflow_and_audit(client):
    body = dict(PAYLOAD, amount=20000, transaction_type="transfer", merchant_category="transfer", beneficiary="BEN-CASE", location="Lagos", country="Nigeria")
    aid = client.post("/api/transactions", json=body).json()["alert"]["id"]
    assert client.patch(f"/api/alerts/{aid}/status", json={"status": "investigating", "analyst": "qa"}).json()["status"] == "investigating"
    assert client.patch(f"/api/alerts/{aid}/status", json={"status": "resolved"}).status_code == 422  # only a decision can resolve
    n = client.post(f"/api/alerts/{aid}/notes", json={"note": "Customer unreachable", "analyst": "qa"})
    assert n.status_code == 201
    assert client.post(f"/api/alerts/{aid}/notes", json={"note": "", "analyst": "qa"}).status_code == 422
    d = client.post(f"/api/alerts/{aid}/decision", json={"decision": "reject", "note": "Blocked", "analyst": "qa"}).json()
    assert d["status"] == "resolved" and d["resolution"] == "rejected" and d["resolved_by"] == "qa" and len(d["notes"]) == 2
    detail = client.get(f"/api/alerts/{aid}").json()
    actions = [h["action"] for h in detail["history"]]
    for a in ("transaction_analyzed", "alert_created", "alert_status_changed", "note_added", "transaction_rejected"):
        assert a in actions
    assert client.post(f"/api/alerts/{aid}/decision", json={"decision": "maybe"}).status_code == 422
    assert client.get("/api/alerts/99999999").status_code == 404
    audit = client.get(f"/api/audit?entity_type=alert&entity_id={aid}").json()
    assert audit["total"] >= 4 and all(i["actor"] for i in audit["items"])


def test_alert_listing_filters(client):
    r = client.get("/api/alerts?status=open&severity=high&page_size=5").json()
    assert r["total"] > 0 and all(a["status"] != "resolved" and a["severity"] == "high" for a in r["items"])
    assert {"pending", "investigating", "resolved"} == set(r["counts"]["by_status"])
    assert client.get("/api/alerts?status=bogus").status_code == 422


def test_whatif_is_monotonic_and_has_counterfactuals(client):
    base = {"customer_id": "CUST-0003", "amount": 50, "transaction_type": "transfer", "beneficiary_mode": "known"}
    lo = client.post("/api/whatif", json={"params": base}).json()
    hi = client.post("/api/whatif", json={"params": {**base, "amount": 8000, "beneficiary_mode": "new", "location_mode": "foreign", "hour": 3}, "baseline": base}).json()
    assert hi["modified"]["score"] > lo["modified"]["score"] and hi["delta"] == pytest.approx(hi["modified"]["score"] - hi["baseline"]["score"], abs=0.11)
    assert hi["modified"]["counterfactuals"]["changes"]
    assert client.post("/api/whatif", json={"params": {**base, "amount": -4}}).status_code == 422
    assert client.post("/api/whatif", json={"params": {**base, "customer_id": "NOPE"}}).status_code == 404


def test_copilot_answers_from_real_data(client):
    d = client.get("/api/dashboard").json()["kpis"]
    r = client.post("/api/copilot", json={"question": "How much transaction value is currently at risk?"}).json()
    assert r["source"] == "local" and r["intent"] == "value_at_risk"
    assert f"{d['open_exposure']:,.2f}" in r["answer"]
    top = client.post("/api/copilot", json={"question": "Which transactions are the riskiest today?"}).json()
    assert top["intent"] == "riskiest" and top["data"]["transactions"]
    assert top["data"]["transactions"][0]["id"] in top["answer"]
    tid = top["data"]["transactions"][0]["id"]
    why = client.post("/api/copilot", json={"question": f"Why was {tid} flagged?"}).json()
    assert why["intent"] == "explain_transaction" and tid in why["answer"] and "Contributing factors" in why["answer"]
    for q, intent in [("What are the most common risk factors?", "risk_factors"), ("Summarize today's financial risk activity.", "summary"),
                      ("What preventive actions are recommended?", "preventive_actions"), ("hello there", "help")]:
        assert client.post("/api/copilot", json={"question": q}).json()["intent"] == intent
    assert client.post("/api/copilot", json={"question": ""}).status_code == 422


def test_reports(client):
    csvr = client.get("/api/reports/transactions.csv?flagged_only=true&limit=20")
    assert csvr.status_code == 200 and csvr.text.splitlines()[0].startswith("transaction_id,customer_id") and len(csvr.text.splitlines()) == 21
    assert "attachment" in csvr.headers["content-disposition"]
    for url in ["/api/reports/executive.pdf", "/api/reports/risk-assessment.pdf"]:
        r = client.get(url)
        assert r.status_code == 200 and r.content.startswith(b"%PDF") and len(r.content) > 2000
    tid = client.get("/api/transactions?flagged_only=true&page_size=1").json()["items"][0]["id"]
    assert client.get(f"/api/reports/transaction/{tid}?format=pdf").content.startswith(b"%PDF")
    assert "## Factors" in client.get(f"/api/reports/transaction/{tid}?format=md").text
    assert client.get(f"/api/reports/transaction/{tid}?format=json").json()["transaction"]["id"] == tid
    aid = client.get("/api/alerts?page_size=1").json()["items"][0]["id"]
    assert client.get(f"/api/reports/investigation/{aid}.pdf").content.startswith(b"%PDF")
    assert client.get("/api/reports/transaction/NOPE").status_code == 404


def test_csv_formula_injection_is_neutralised():
    from app.reports import _csv_safe
    assert _csv_safe("=HYPERLINK(\"x\")").startswith("'") and _csv_safe("normal") == "normal"


def test_csv_upload_validation(client):
    csv_text = ("customer_id,amount,timestamp,merchant,location,transaction_type,country,merchant_category,beneficiary\n"
                "CUST-0004,30.00,2026-01-10 10:00:00,Corner Cafe,Austin,purchase,United States,restaurants,\n"
                "CUST-0004,9000,2026-01-10 10:05:00,Bank Transfer,Lagos,transfer,Nigeria,transfer,BEN-UP1\n"
                "CUST-0004,-3,2026-01-10 10:06:00,Bad,Austin,purchase,United States,groceries,\n"
                "CUST-0004,5,garbage,Bad,Austin,purchase,United States,groceries,\n"
                "CUST-0004,5,2026-01-10 10:07:00,Bad,Austin,refund,United States,groceries,\n")
    r = client.post("/api/transactions/upload", files={"file": ("t.csv", csv_text, "text/csv")})
    assert r.status_code == 200
    j = r.json()
    assert j["total_rows"] == 5 and j["valid_rows"] == 2 and j["invalid_rows"] == 3 and len(j["errors"]) == 3
    assert j["transactions"] == 2 and sum(j["risk_levels"].values()) == 2
    bad = client.post("/api/transactions/upload", files={"file": ("t.csv", "a,b\n1,2\n", "text/csv")})
    assert bad.status_code == 422 and "Missing required column" in bad.json()["detail"]
    allbad = client.post("/api/transactions/upload", files={"file": ("t.csv", "customer_id,amount,timestamp,merchant,location,transaction_type\nX,-1,x,y,z,w\n", "text/csv")})
    assert allbad.status_code == 422
    assert client.post("/api/transactions/upload", files={"file": ("t.csv", b"\xff\xfe\x00bad", "text/csv")}).status_code == 422


def test_analytics_endpoints(client):
    ri = client.get("/api/analytics/risk-intelligence").json()
    assert ri["factors"] and ri["by_hour"] and ri["model"]["ml_weight"] == 0.25 and "ml_anomaly" not in {f["key"] for f in ri["factors"]}
    im = client.get("/api/analytics/impact").json()
    types = {m["type"] for m in im["metrics"]}
    assert {"calculated", "estimate", "simulated"} <= types
    assert "not confirmed fraud" in im["disclaimer"].lower()


def test_settings_do_not_leak_secrets(client):
    s = client.get("/api/settings").json()
    assert "key" not in str(s).lower().replace("keys", "") or "api_key" not in str(s).lower()
    assert s["llm"]["configured"] is False and "synthetic" in s["disclaimer"].lower()


def test_security_headers_and_cors(client):
    r = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in evil.headers


def test_zz_demo_reset_restores_seed(client):
    client.post("/api/transactions", json=PAYLOAD)
    r = client.post("/api/demo/reset")
    assert r.status_code == 200 and r.json()["status"] == "reset"
    st = client.get("/api/demo/status").json()
    assert st["transactions"] == r.json()["transactions"] and st["synthetic"] is True and st["agent_runs"] == r.json()["agent_runs"]
    assert client.get("/api/alerts?status=open").json()["total"] > 0
