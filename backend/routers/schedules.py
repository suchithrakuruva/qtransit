"""Smart Timetable Scheduling Router module (/api/schedules)."""

from fastapi import APIRouter

PREFIXES = ("/api/schedules", "/api/export/schedules.csv")
TAG = "Schedules"
router = APIRouter(prefix="/api/schedules", tags=[TAG])
