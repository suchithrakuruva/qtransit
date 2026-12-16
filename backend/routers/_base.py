"""Shared Swagger tag configuration and modular APIRouter binder."""

from __future__ import annotations

from typing import Iterable, List
from fastapi import FastAPI
from fastapi.routing import APIRoute

OPENAPI_TAGS = [
    {"name": "Auth", "description": "JWT login, registration, passwordless OTP & role-based access control (/api/auth)."},
    {"name": "Drivers", "description": "Driver registration, verification, assignment & trip controls (/api/drivers)."},
    {"name": "Passengers", "description": "Passenger registration, dashboards, search, favourites & journeys (/api/passengers)."},
    {"name": "Admin", "description": "Transport Admin control centre KPIs, approvals & settings (/api/admin)."},
    {"name": "Buses", "description": "Bus fleet CRUD, status tracking, driver/route assignment & history (/api/buses)."},
    {"name": "Routes", "description": "Transit corridors, ordered stop sequences & route performance (/api/routes)."},
    {"name": "Stops", "description": "Bus stop coordinates, demand & nearby corridors (/api/stops)."},
    {"name": "Schedules", "description": "OR-Tools CP-SAT timetable generation, saving & publishing (/api/schedules)."},
    {"name": "Trips", "description": "Individual scheduled & live trip tracking and updates (/api/trips)."},
    {"name": "Demand", "description": "XGBoost passenger demand model training & prediction (/api/demand)."},
    {"name": "Allocation", "description": "CP-SAT constraint-based bus-to-route allocation (/api/allocation)."},
    {"name": "Optimization", "description": "Hybrid & classical fleet optimization runs & fleet application (/api/optimization)."},
    {"name": "Rescheduling", "description": "Rolling-horizon dynamic rescheduling & impact history (/api/rescheduling)."},
    {"name": "Occupancy", "description": "Crowd estimation & normalized OccupancyRecord telemetry (/api/occupancy)."},
    {"name": "Fuel", "description": "Fuel/energy logs, efficiency & configurable cost analytics (/api/fuel)."},
    {"name": "Maintenance", "description": "Vehicle maintenance scheduling, logging & resolution (/api/maintenance)."},
    {"name": "Notifications", "description": "Backend event-driven notifications & unread counts (/api/notifications)."},
    {"name": "Simulation", "description": "Live fleet GPS simulation engine, incidents & WebSockets (/api/simulation)."},
    {"name": "Quantum", "description": "Qiskit QUBO & QAOA experimental optimization lab (/api/quantum)."},
]


def tag_routes_by_prefixes(app: FastAPI, prefix_tag_rules: List[tuple[Iterable[str], str]]) -> None:
    """Assign clean domain Swagger tags to registered APIRoutes based on URL prefixes."""
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for prefixes, tag_name in prefix_tag_rules:
            if any(route.path.startswith(pfx) for pfx in prefixes):
                route.tags = [tag_name]
                break
