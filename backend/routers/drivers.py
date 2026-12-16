"""Driver Registration, Assignment & Trip Controls Router module (/api/drivers)."""

from fastapi import APIRouter

PREFIXES = ("/api/drivers", "/api/driver")
TAG = "Drivers"
router = APIRouter(prefix="/api/drivers", tags=[TAG])
