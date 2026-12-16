"""Live Fleet GPS Simulation & WebSocket Router module (/api/simulation)."""

from fastapi import APIRouter

PREFIXES = ("/api/simulation",)
TAG = "Simulation"
router = APIRouter(prefix="/api/simulation", tags=[TAG])
