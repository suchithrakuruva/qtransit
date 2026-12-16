"""Optimization Engine REST API module (/api/optimization)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import require_roles
from backend.database import get_db
from backend.models import User
from backend.schemas import OptimizationRequest

router = APIRouter(prefix="/api/optimization", tags=["Optimization"])


@router.post("/run")
def execute_optimization(
    payload: OptimizationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    """Run classical OR-Tools CP-SAT, Quantum QAOA, or hybrid optimization."""
    from backend.main import trigger_optimization

    return trigger_optimization(payload=payload, db=db, user=user)


@router.get("/runs")
def get_optimization_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """List stored optimization runs."""
    from backend.main import list_optimization_runs

    return list_optimization_runs(limit=limit, db=db, _=_)


@router.post("/{run_id}/apply")
def apply_optimization(
    run_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher"])),
):
    """Apply an optimization run directly to the active fleet."""
    from backend.main import apply_optimization_run

    return apply_optimization_run(run_id=run_id, db=db, user=user)
