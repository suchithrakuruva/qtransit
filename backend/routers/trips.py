"""Trips REST API module (/api/trips) backed by ScheduleTrip & RBAC."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.auth import require_roles
from backend.database import get_db
from backend.models import BusVehicle, Driver, OptimizationRun, ScheduleTrip, TransitRoute, User
from backend.schemas import ScheduleTripUpdate

router = APIRouter(prefix="/api/trips", tags=["Trips"])


@router.get("")
def list_trips(
    route_id: Optional[int] = Query(default=None, ge=1),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "dispatcher", "analyst", "driver", "passenger", "viewer"])),
):
    """List scheduled and active trips respecting role visibility boundaries."""
    q = db.query(ScheduleTrip)
    if current_user.role in ("driver", "passenger", "viewer"):
        published = (
            db.query(OptimizationRun)
            .filter(OptimizationRun.is_applied == True, OptimizationRun.status == "published")
            .order_by(OptimizationRun.id.desc())
            .first()
        )
        if published:
            q = q.filter(ScheduleTrip.optimization_run_id == published.id)
        if current_user.role == "driver":
            drv = db.query(Driver).filter(Driver.user_id == current_user.id).first()
            if drv:
                q = q.filter((ScheduleTrip.driver_id == drv.id) | (ScheduleTrip.bus_id == drv.assigned_bus_id))

    if route_id is not None:
        q = q.filter(ScheduleTrip.route_id == route_id)
    if status:
        q = q.filter(ScheduleTrip.status == status)

    rows = q.order_by(ScheduleTrip.departure_time.asc()).limit(limit).all()
    routes = {r.id: r for r in db.query(TransitRoute).all()}
    buses = {b.id: b for b in db.query(BusVehicle).all()}
    drivers = {d.id: d for d in db.query(Driver).all()}
    return [
        {
            "id": t.id,
            "schedule_id": t.schedule_id,
            "route_id": t.route_id,
            "route_code": routes[t.route_id].code if t.route_id in routes else "?",
            "bus_id": t.bus_id,
            "bus_number": buses[t.bus_id].fleet_number if t.bus_id in buses else "Unassigned",
            "driver_id": t.driver_id,
            "driver_name": drivers[t.driver_id].full_name if t.driver_id in drivers else "Reserve",
            "departure_time": t.departure_time,
            "arrival_time": t.arrival_time,
            "direction": t.direction,
            "predicted_demand": t.predicted_demand,
            "assigned_capacity": t.assigned_capacity,
            "utilization_pct": t.utilization_pct,
            "status": t.status,
        }
        for t in rows
    ]


@router.get("/{trip_id}")
def get_trip_detail(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "dispatcher", "analyst", "driver", "passenger", "viewer"])),
):
    """Retrieve single trip details by ID with role access check."""
    trip = db.query(ScheduleTrip).filter(ScheduleTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    if current_user.role == "driver":
        drv = db.query(Driver).filter(Driver.user_id == current_user.id).first()
        if not drv or (trip.driver_id != drv.id and trip.bus_id != drv.assigned_bus_id):
            raise HTTPException(status_code=403, detail="Drivers may only view their own assigned trips.")
    route = db.query(TransitRoute).filter(TransitRoute.id == trip.route_id).first()
    bus = db.query(BusVehicle).filter(BusVehicle.id == trip.bus_id).first() if trip.bus_id else None
    return {
        "id": trip.id,
        "schedule_id": trip.schedule_id,
        "route_id": trip.route_id,
        "route_code": route.code if route else None,
        "bus_id": trip.bus_id,
        "bus_number": bus.fleet_number if bus else None,
        "driver_id": trip.driver_id,
        "departure_time": trip.departure_time,
        "arrival_time": trip.arrival_time,
        "direction": trip.direction,
        "predicted_demand": trip.predicted_demand,
        "assigned_capacity": trip.assigned_capacity,
        "utilization_pct": trip.utilization_pct,
        "status": trip.status,
    }


@router.patch("/{trip_id}")
def patch_trip(
    trip_id: int,
    payload: ScheduleTripUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "dispatcher", "driver"])),
):
    """Update a trip with conflict checking and event notifications."""
    from backend.main import update_schedule_trip

    return update_schedule_trip(trip_id=trip_id, payload=payload, db=db, user=user)
