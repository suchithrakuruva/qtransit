"""Authentication, JWT & Rate-Limited OTP Router module (/api/auth)."""

from fastapi import APIRouter

PREFIXES = ("/api/auth",)
TAG = "Auth"
router = APIRouter(prefix="/api/auth", tags=[TAG])
