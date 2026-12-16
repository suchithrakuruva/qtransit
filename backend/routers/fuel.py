"""Fuel Consumption & Cost Analytics REST API module (/api/fuel)."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import require_roles
from backend.database import get_db
from backend.models import User
from backend.schemas import FuelLogCreate, FuelPricesUpdate

router = APIRouter(prefix="/api/fuel", tags=["Fuel"])


@router.get("/logs")
def get_fuel_logs(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    """List recent fuel/energy consumption entries with calculated efficiency and cost per km."""
    from backend.main import list_fuel_logs

    return list_fuel_logs(limit=limit, db=db, _=_)


@router.post("/logs", status_code=201)
def add_fuel_log(
    payload: FuelLogCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    """Record a fuel/energy consumption log using configured sample unit prices."""
    from backend.main import create_fuel_log

    return create_fuel_log(payload=payload, db=db, user=user)


@router.get("/analytics")
def get_fuel_analytics(
    electric_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    hybrid_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    cng_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    diesel_price: Optional[float] = Query(default=None, gt=0.01, le=50.0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """Return fuel consumption, daily/monthly expenditure & bus/route comparisons."""
    from backend.main import get_fuel_and_cost_analytics

    return get_fuel_and_cost_analytics(
        electric_price=electric_price,
        hybrid_price=hybrid_price,
        cng_price=cng_price,
        diesel_price=diesel_price,
        db=db,
        _=_,
    )


@router.post("/prices")
def update_fuel_prices(
    payload: FuelPricesUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "analyst"])),
):
    """Update configurable sample fuel prices."""
    from backend.main import update_sample_fuel_prices

    return update_sample_fuel_prices(payload=payload, db=db, user=user)
