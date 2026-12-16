"""XGBoost Passenger Demand Prediction REST API module (/api/demand)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_roles
from backend.database import get_db
from backend.models import User
from backend.schemas import DemandPredictRequest

router = APIRouter(prefix="/api/demand", tags=["Demand"])


@router.get("/metrics")
def demand_model_metrics(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Return XGBoost evaluation metrics (MAE, RMSE, R2) and training dataset disclosure."""
    from backend.main import get_ml_metrics

    return get_ml_metrics(db=db, _=_)


@router.post("/train")
def demand_model_train(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "analyst", "dispatcher"])),
):
    """Retrain XGBoost demand predictor and save updated model artifact."""
    from backend.main import train_ml_model

    return train_ml_model(db=db, user=user)


@router.post("/load")
def demand_model_load(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["admin", "analyst", "dispatcher"])),
):
    """Load persisted XGBoost demand artifact from disk."""
    from backend.main import load_saved_ml_model

    return load_saved_ml_model(db=db, user=user)


@router.post("/predict")
def demand_predict(
    payload: DemandPredictRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Predict passenger demand by stop, route, time slot, peak and off-peak windows."""
    from backend.main import predict_demand

    return predict_demand(payload=payload, db=db, _=_)
