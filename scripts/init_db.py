#!/usr/bin/env python3
"""Create tables, seed the synthetic demo data and train the model. Safe to run repeatedly (skips if data exists)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import services  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402

if __name__ == "__main__":
    init_db()
    with SessionLocal() as db:
        print(services.seed_demo(db) if hasattr(services, "seed_demo") else "seed_demo missing")
