"""Pydantic request models with strict validation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TxnType = Literal["purchase", "transfer", "bill_payment", "withdrawal", "salary"]
PayMethod = Literal["card", "upi_wallet", "bank_transfer", "cash"]
SAFE_TEXT = r"^[^\x00-\x1f<>]*$"  # no control characters or angle brackets


class _Base(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class TransactionIn(_Base):
    customer_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    amount: float = Field(gt=0, le=10_000_000, allow_inf_nan=False)
    currency: str = Field("USD", pattern=r"^[A-Z]{3}$")
    timestamp: datetime | None = None
    merchant: str = Field(min_length=1, max_length=120, pattern=SAFE_TEXT)
    merchant_category: str = Field("other", min_length=1, max_length=60, pattern=r"^[a-z0-9_]+$")
    location: str = Field(min_length=1, max_length=80, pattern=SAFE_TEXT)
    country: str = Field(min_length=1, max_length=80, pattern=SAFE_TEXT)
    payment_method: PayMethod = "card"
    beneficiary: str | None = Field(None, max_length=80, pattern=r"^[A-Za-z0-9_\- ]*$")
    transaction_type: TxnType
    status: Literal["success", "failed"] = "success"

    @field_validator("timestamp")
    @classmethod
    def _ts(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        if v.tzinfo is not None:
            v = v.astimezone(timezone.utc).replace(tzinfo=None)
        if v > datetime.utcnow() + timedelta(days=1):
            raise ValueError("timestamp cannot be more than one day in the future")
        return v

    @field_validator("beneficiary")
    @classmethod
    def _ben(cls, v: str | None) -> str | None:
        return v or None


class WhatIfParams(_Base):
    customer_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    amount: float = Field(gt=0, le=10_000_000, allow_inf_nan=False)
    transaction_type: TxnType = "purchase"
    merchant_category: str = Field("shopping", pattern=r"^[a-z0-9_]+$", max_length=60)
    location_mode: Literal["home", "other_domestic", "foreign"] = "home"
    hour: int = Field(14, ge=0, le=23)
    beneficiary_mode: Literal["known", "new", "none"] = "none"
    recent_10m: int = Field(0, ge=0, le=15)
    failed_24h: int = Field(0, ge=0, le=8)


class WhatIfIn(_Base):
    params: WhatIfParams
    baseline: WhatIfParams | None = None


class SimOverrides(_Base):
    amount: float | None = Field(None, gt=0, le=10_000_000, allow_inf_nan=False)
    merchant: str | None = Field(None, min_length=1, max_length=120, pattern=SAFE_TEXT)
    merchant_category: str | None = Field(None, pattern=r"^[a-z0-9_]+$", max_length=60)
    location: str | None = Field(None, min_length=1, max_length=80, pattern=SAFE_TEXT)
    country: str | None = Field(None, min_length=1, max_length=80, pattern=SAFE_TEXT)
    transaction_type: TxnType | None = None
    beneficiary: str | None = Field(None, max_length=80, pattern=r"^[A-Za-z0-9_\- ]*$")


class SimulatorRunIn(_Base):
    scenario: str = Field(pattern=r"^[a-z_]{1,40}$")
    customer_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{1,32}$")
    overrides: SimOverrides = SimOverrides()
    analyst: str = Field("simulator-user", min_length=1, max_length=60, pattern=r"^[A-Za-z0-9 _.@-]+$")


class StatusIn(_Base):
    status: Literal["pending", "investigating"]
    analyst: str = Field("analyst", min_length=1, max_length=60, pattern=r"^[A-Za-z0-9 _.@-]+$")


class NoteIn(_Base):
    note: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00-\x08\x0b-\x1f]*$")
    analyst: str = Field("analyst", min_length=1, max_length=60, pattern=r"^[A-Za-z0-9 _.@-]+$")


class DecisionIn(_Base):
    decision: Literal["approve", "reject"]
    note: str | None = Field(None, max_length=2000)
    analyst: str = Field("analyst", min_length=1, max_length=60, pattern=r"^[A-Za-z0-9 _.@-]+$")


class CopilotIn(_Base):
    question: str = Field(min_length=1, max_length=500)
    transaction_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{1,32}$")
