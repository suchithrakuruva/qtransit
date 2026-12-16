"""Transport Admin Dashboard, Approvals, Settings & Schema Router module (/api/admin)."""

from fastapi import APIRouter

PREFIXES = ("/api/admin", "/api/users", "/api/audit-logs", "/api/database")
TAG = "Admin"
router = APIRouter(prefix="/api/admin", tags=[TAG])
