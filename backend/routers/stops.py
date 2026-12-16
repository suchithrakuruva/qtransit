"""Bus Stops Management Router module (/api/stops)."""

from fastapi import APIRouter

PREFIXES = ("/api/stops",)
TAG = "Stops"
router = APIRouter(prefix="/api/stops", tags=[TAG])
