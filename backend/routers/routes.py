"""Routes & Navigation Router module (/api/routes)."""

from fastapi import APIRouter

PREFIXES = ("/api/routes", "/api/navigation")
TAG = "Routes"
router = APIRouter(prefix="/api/routes", tags=[TAG])
