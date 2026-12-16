"""Intelligent Bus Allocation (OR-Tools CP-SAT) REST API module (/api/allocation)."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import require_roles
from backend.database import get_db
from backend.models import User
from backend.schemas import OptimizationRequest

router = APIRouter(prefix="/api/allocation", tags=["Allocation"])


@router.post("/optimize")
def run_bus_allocation(
    payload: Optional[OptimizationRequest] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    """Run OR-Tools CP-SAT bus-to-route allocation and return before/after comparisons."""
    from backend.main import generate_optimal_bus_allocation

    return generate_optimal_bus_allocation(payload=payload, db=db, user=user)


@router.get("/runs")
def list_allocation_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """List saved allocation and optimization runs."""
    from backend.main import list_optimization_runs

    return list_optimization_runs(limit=limit, db=db, _=_)
