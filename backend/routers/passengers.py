"""Passenger Registration, Search, Favourites & Journeys Router module (/api/passengers)."""

from fastapi import APIRouter

PREFIXES = ("/api/passengers", "/api/passenger")
TAG = "Passengers"
router = APIRouter(prefix="/api/passengers", tags=[TAG])
