"""Event-Driven Notifications & Unread Alerts Router module (/api/notifications)."""

from fastapi import APIRouter

PREFIXES = ("/api/notifications",)
TAG = "Notifications"
router = APIRouter(prefix="/api/notifications", tags=[TAG])
