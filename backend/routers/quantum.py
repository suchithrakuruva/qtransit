"""Quantum QUBO & QAOA Optimization Lab Router module (/api/quantum)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth import require_roles
from backend.database import get_db
from backend.models import QuantumExperiment, User

PREFIXES = ("/api/quantum",)
TAG = "Quantum"
router = APIRouter(prefix="/api/quantum", tags=[TAG])


@router.get("/experiments")
def list_quantum_experiments(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "dispatcher", "analyst", "viewer"])),
):
    """List saved Qiskit QUBO/QAOA vs Classical OR-Tools CP-SAT experiments."""
    rows = (
        db.query(QuantumExperiment)
        .order_by(QuantumExperiment.created_at.desc(), QuantumExperiment.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": e.id,
            "problem_label": e.problem_label,
            "num_buses": e.num_buses,
            "num_routes": e.num_routes,
            "num_binary_vars": e.num_binary_vars,
            "num_qubits": e.num_qubits,
            "qaoa_reps": e.qaoa_reps,
            "classical_optimizer": e.classical_optimizer,
            "simulator_backend": e.simulator_backend,
            "quantum_status": e.quantum_status,
            "error_message": e.error_message,
            "classical_objective": e.classical_objective,
            "classical_time_ms": e.classical_time_ms,
            "classical_violations": e.classical_violations,
            "quantum_objective": e.quantum_objective,
            "quantum_time_ms": e.quantum_time_ms,
            "quantum_violations": e.quantum_violations,
            "optimality_gap_pct": e.optimality_gap_pct,
            "best_bitstring": e.best_bitstring,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]
