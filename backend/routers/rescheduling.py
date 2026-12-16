"""Rolling-Horizon Dynamic Rescheduling Router module (/api/rescheduling)."""

from fastapi import APIRouter

PREFIXES = ("/api/rescheduling",)
TAG = "Rescheduling"
router = APIRouter(prefix="/api/rescheduling", tags=[TAG])
