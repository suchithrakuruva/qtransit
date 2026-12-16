"""Modular FastAPI Router Registry across all 19 REST API domains."""

from __future__ import annotations

from fastapi import FastAPI

from backend.routers import (
    admin,
    allocation,
    auth,
    buses,
    demand,
    drivers,
    fuel,
    maintenance,
    notifications,
    occupancy,
    optimization,
    passengers,
    quantum,
    rescheduling,
    routes,
    schedules,
    simulation,
    stops,
    trips,
)
from backend.routers._base import OPENAPI_TAGS, tag_routes_by_prefixes

API_ROUTER_MODULES = [
    auth,
    drivers,
    passengers,
    admin,
    buses,
    routes,
    stops,
    schedules,
    trips,
    demand,
    allocation,
    optimization,
    rescheduling,
    occupancy,
    fuel,
    maintenance,
    notifications,
    simulation,
    quantum,
]


def register_api_routers(app: FastAPI) -> None:
    """Attach domain APIRouters and organize Swagger/OpenAPI tags cleanly."""
    for mod in (trips, demand, allocation, optimization, occupancy, fuel, quantum):
        app.include_router(mod.router)

    # Order matters: check more specific sub-prefixes before broader /api/admin prefixes
    prefix_tag_rules = [
        (("/api/auth",), auth.TAG),
        (("/api/drivers", "/api/driver"), drivers.TAG),
        (("/api/passengers", "/api/passenger"), passengers.TAG),
        (("/api/buses",), buses.TAG),
        (("/api/routes", "/api/navigation"), routes.TAG),
        (("/api/stops",), stops.TAG),
        (("/api/schedules", "/api/export/schedules.csv"), schedules.TAG),
        (("/api/trips",), "Trips"),
        (("/api/demand", "/api/ml"), "Demand"),
        (("/api/allocation", "/api/optimize/allocate-buses"), "Allocation"),
        (("/api/optimization", "/api/optimize"), "Optimization"),
        (("/api/rescheduling",), rescheduling.TAG),
        (("/api/occupancy", "/api/crowd", "/api/admin/analytics/crowd"), "Occupancy"),
        (("/api/fuel", "/api/fuel-logs", "/api/admin/analytics/fuel"), "Fuel"),
        (("/api/maintenance",), maintenance.TAG),
        (("/api/notifications", "/api/admin/notifications"), notifications.TAG),
        (("/api/simulation",), simulation.TAG),
        (("/api/quantum",), quantum.TAG),
        (("/api/admin", "/api/users", "/api/audit-logs", "/api/database", "/api/export/performance-report.json"), admin.TAG),
    ]
    tag_routes_by_prefixes(app, prefix_tag_rules)
    app.openapi_tags = OPENAPI_TAGS
