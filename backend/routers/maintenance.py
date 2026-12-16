"""Maintenance Management Router module (/api/maintenance)."""

from fastapi import APIRouter

PREFIXES = ("/api/maintenance",)
TAG = "Maintenance"
router = APIRouter(prefix="/api/maintenance", tags=[TAG])
