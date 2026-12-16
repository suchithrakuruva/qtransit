"""Standalone idempotent database initialization, migration & seed runner."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.database import Base, SessionLocal, engine
from backend.ml_engine import forecaster
from backend.optimizer import run_optimization
from backend.seed import seed_database
from backend.models import OptimizationRun, User


def main() -> None:
    print(f"[QTransit DB] Initializing schema on {engine.url}...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        forecaster._ensure_trained(db)
        if db.query(OptimizationRun).count() == 0:
            admin = db.query(User).filter(User.role == "admin").first()
            run_optimization(
                db=db,
                user=admin,
                algorithm="hybrid_quantum_classical",
                qaoa_reps=1,
                qaoa_maxiter=20,
                apply_immediately=True,
            )
        print("[QTransit DB] Database seeded and verified successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
