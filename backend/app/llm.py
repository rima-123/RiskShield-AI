"""Optional LLM adapter (Gemini or OpenAI via plain HTTPS). Never required.

If no API key is configured, or a call fails, callers fall back to the deterministic local engine.
Keys are read from environment variables only and are never logged or returned by the API.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import settings

log = logging.getLogger("riskshield.llm")

SYSTEM_PROMPT = (
    "You are the explanation layer of RiskShield AI, a financial risk-management PROTOTYPE that uses "
    "synthetic demo data. Answer ONLY from the facts provided in the JSON context. Do not invent "
    "numbers, transactions or customers. Never claim fraud is certain; risk scores are indicators, not "
    "probabilities. Never claim real accounts are controlled; actions are recommendations that need "
    "human approval. Be concise and professional."
)


def available() -> bool:
    return settings.llm_provider != "none"


def provider_label() -> str:
    p = settings.llm_provider
    if p == "gemini":
        return f"Gemini ({settings.gemini_model})"
    if p == "openai":
        return f"OpenAI ({settings.openai_model})"
    return "none"


def complete(prompt: str, system: str = SYSTEM_PROMPT) -> str | None:
    """Return model text, or None if no provider is configured or the call failed."""
    provider = settings.llm_provider
    if provider == "none":
        return None
    try:
        with httpx.Client(timeout=settings.llm_timeout_s) as client:
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
                r = client.post(
                    url,
                    headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
                    json={
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
                    },
                )
                r.raise_for_status()
                data: dict[str, Any] = r.json()
                parts = data["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts).strip() or None
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "temperature": 0.2,
                    "max_tokens": 600,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            return (r.json()["choices"][0]["message"]["content"] or "").strip() or None
    except Exception as exc:  # network, auth, quota, parsing ...
        log.warning("LLM call failed (%s); falling back to local engine", type(exc).__name__)
        return None
