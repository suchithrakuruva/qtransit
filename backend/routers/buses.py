"""Bus Fleet Management Router module (/api/buses)."""

from fastapi import APIRouter

PREFIXES = ("/api/buses",)
TAG = "Buses"
router = APIRouter(prefix="/api/buses", tags=[TAG])
