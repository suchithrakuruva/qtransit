"""Crowd & Occupancy Estimation REST API module (/api/occupancy)."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_roles
from backend.database import get_db
from backend.models import BusVehicle, OccupancyRecord, TransitRoute, User
from backend.schemas import OccupancyEstimateRequest

router = APIRouter(prefix="/api/occupancy", tags=["Occupancy"])


@router.post("/estimate")
def estimate_occupancy(
    payload: OccupancyEstimateRequest,
    _: User = Depends(get_current_user),
):
    """Compute occupancy percentage and crowd tier (Low/Moderate/High/Full)."""
    from backend.main import estimate_occupancy_endpoint

    return estimate_occupancy_endpoint(payload=payload, _=_)


@router.get("/analytics")
def occupancy_analytics(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """Return network-wide crowd estimation breakdown across buses, routes and stops."""
    from backend.main import get_crowd_estimation_analytics

    return get_crowd_estimation_analytics(db=db, _=_)


@router.get("/records")
def list_occupancy_records(
    bus_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """List persisted normalized occupancy_records rows."""
    q = db.query(OccupancyRecord)
    if bus_id is not None:
        q = q.filter(OccupancyRecord.bus_id == bus_id)
    rows = q.order_by(OccupancyRecord.recorded_at.desc(), OccupancyRecord.id.desc()).limit(limit).all()
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    routes = {r.id: r for r in db.query(TransitRoute).all()}
    return [
        {
            "id": o.id,
            "bus_id": o.bus_id,
            "fleet_number": buses[o.bus_id].fleet_number if o.bus_id in buses else "?",
            "route_id": o.route_id,
            "route_code": routes[o.route_id].code if o.route_id in routes else None,
            "estimated_passengers": o.estimated_passengers,
            "bus_capacity": o.bus_capacity,
            "occupancy_pct": o.occupancy_pct,
            "crowd_level": o.crowd_level,
            "is_sensor_verified": o.is_sensor_verified,
            "source_type": o.source_type,
            "recorded_at": o.recorded_at.isoformat(),
        }
        for o in rows
    ]
