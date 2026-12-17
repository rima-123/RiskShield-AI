"""Optional LLM integration: local fallback by default, clear labelling, graceful failure."""
from app import llm
from app.config import settings


def test_no_key_means_local(client):
    assert settings.llm_provider == "none" and llm.available() is False and llm.complete("hi") is None
    r = client.post("/api/copilot", json={"question": "Summarize today's financial risk activity."}).json()
    assert r["source"] == "local" and r["llm_fallback"] is False


def test_llm_answer_is_labelled(client, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda prompt, system=llm.SYSTEM_PROMPT: "LLM says hello")
    r = client.post("/api/copilot", json={"question": "Summarize today's financial risk activity."}).json()
    assert r["source"] == "llm" and r["answer"] == "LLM says hello"


def test_llm_failure_falls_back_to_local(client, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda prompt, system=llm.SYSTEM_PROMPT: None)
    r = client.post("/api/copilot", json={"question": "Summarize today's financial risk activity."}).json()
    assert r["source"] == "local" and r["llm_fallback"] is True and "transactions" in r["answer"]


def test_llm_polishes_explanations_when_enabled(client, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda prompt, system=llm.SYSTEM_PROMPT: "Polished explanation.")
    body = {"customer_id": "CUST-0003", "amount": 9000, "merchant": "Bank Transfer", "location": "Lagos", "country": "Nigeria",
            "transaction_type": "transfer", "merchant_category": "transfer", "beneficiary": "BEN-LLM"}
    j = client.post("/api/transactions", json=body).json()
    assert j["explanation"]["source"] == "llm" and j["transaction"]["explanation"] == "Polished explanation." and j["agent_run"]["llm_used"] is True


def test_provider_selection(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    s = type(settings)(gemini_api_key="k")
    assert s.llm_provider == "gemini"
    assert type(settings)(openai_api_key="k").llm_provider == "openai"
    monkeypatch.setenv("LLM_PROVIDER", "none")
    assert type(settings)(gemini_api_key="k").llm_provider == "none"


def test_http_request_shape_gemini_and_openai(monkeypatch):
    sent = {}

    class R:
        def __init__(self, data): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    class C:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, json=None):
            sent.update(url=url, headers=headers, json=json)
            if "googleapis" in url:
                return R({"candidates": [{"content": {"parts": [{"text": "gem"}]}}]})
            return R({"choices": [{"message": {"content": "oai"}}]})

    monkeypatch.setattr(llm.httpx, "Client", C)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setattr(settings, "gemini_api_key", "SECRET-G")
    monkeypatch.setattr(settings, "openai_api_key", "")
    assert llm.complete("q") == "gem" and "SECRET-G" not in sent["url"] and sent["headers"]["x-goog-api-key"] == "SECRET-G"
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "SECRET-O")
    assert llm.complete("q") == "oai" and sent["headers"]["Authorization"] == "Bearer SECRET-O"
