"""XGBoost + Scikit-learn Passenger Demand Forecasting Engine.

Uses engineered temporal, spatial (stop & route), lag (previous demand), historical baseline,
time-of-year, and special event features with joblib model persistence and MAE/RMSE evaluation.
Clearly labels synthetic training datasets and never claims official APSRTC records unless provided.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.metrics import (
    mean_absolute_error,
    mean_absolute_percentage_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from backend.config import settings
from backend.models import DemandRecord, TransitRoute, TransitStop

PEAK_HOURS = {7, 8, 9, 17, 18, 19}
TIME_SLOTS = [
    ("Early Morning", "05:00 - 07:00", [5, 6], "non_peak"),
    ("Morning Peak", "07:00 - 10:00", [7, 8, 9], "peak"),
    ("Midday Off-Peak", "10:00 - 16:00", [10, 11, 12, 13, 14, 15], "non_peak"),
    ("Evening Peak", "16:00 - 20:00", [16, 17, 18, 19], "peak"),
    ("Night", "20:00 - 23:00", [20, 21, 22], "non_peak"),
]


class XGBoostDemandForecaster:
    """XGBoost + Scikit-learn demand prediction pipeline with persistence and stop/route/slot forecasts."""

    def __init__(self) -> None:
        self.pipeline: Optional[Pipeline] = None
        self.route_ids: List[int] = []
        self.stop_ids: List[int] = []
        self.metrics: Dict[str, Any] = {}
        self.feature_importances: List[Dict[str, Any]] = []
        self.residual_std: float = 10.0
        self.trained_at: Optional[str] = None
        self.loaded_from_artifact: bool = False
        self.route_hour_baseline: Dict[Tuple[int, int], float] = {}
        self.stop_hour_baseline: Dict[Tuple[int, int], float] = {}
        self.global_baseline: float = 65.0

    @property
    def _model_binary_path(self) -> Path:
        return Path(settings.MODEL_ARTIFACT_PATH).with_suffix(".joblib")

    @property
    def _metadata_json_path(self) -> Path:
        return Path(settings.MODEL_ARTIFACT_PATH)

    @staticmethod
    def _generate_synthetic_training_data(
        routes: List[TransitRoute],
        stops: List[TransitStop],
    ) -> pd.DataFrame:
        """Generate clearly labelled synthetic training data when DB history is insufficient (<48 rows)."""
        rng = np.random.default_rng(101)
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        start_dt = now - timedelta(days=21)
        stop_map = {s.id: s for s in stops}
        rows: List[Dict[str, Any]] = []

        for day_offset in range(21):
            day_dt = start_dt + timedelta(days=day_offset)
            dow = day_dt.weekday()
            is_weekend = dow >= 5
            is_holiday = day_offset == 13
            weather = float(rng.choice([1.0, 1.0, 1.15, 0.92, 1.25]))
            temp = float(22.0 + 4.5 * math.sin(day_offset * 0.35))
            for hour in range(24):
                ts = day_dt + timedelta(hours=hour)
                if is_weekend or is_holiday:
                    curve = 0.14 + 0.70 * math.exp(-((hour - 13.5) ** 2) / 18.0) + 0.28 * math.exp(-((hour - 19.0) ** 2) / 10.0)
                else:
                    curve = (
                        (0.08 if (hour < 5 or hour >= 23) else 0.18)
                        + 1.12 * math.exp(-((hour - 8.5) ** 2) / 4.8)
                        + 1.20 * math.exp(-((hour - 17.8) ** 2) / 5.5)
                        + 0.50 * math.exp(-((hour - 13.0) ** 2) / 16.0)
                    )
                event_factor = 1.35 if (dow in (4, 5) and hour in (18, 19, 20) and day_offset % 3 == 0) else 1.0
                for idx, route in enumerate(routes):
                    seq = route.stop_sequence_json or ([stops[0].id] if stops else [1])
                    sid = seq[(hour + day_offset) % len(seq)]
                    st = stop_map.get(sid)
                    rate = st.base_demand_rate if st else 1.0
                    hub_type = st.hub_type if st else "standard"
                    base = max(75, 160 - idx * 12)
                    pax = max(4, int(round(base * (0.7 + 0.3 * rate) * curve * weather * event_factor * rng.normal(1.0, 0.06))))
                    rows.append(
                        {
                            "route_id": route.id,
                            "stop_id": sid,
                            "stop_base_demand_rate": rate,
                            "stop_hub_type": hub_type,
                            "timestamp": ts,
                            "hour_of_day": hour,
                            "day_of_week": dow,
                            "weather_factor": weather,
                            "event_factor": event_factor,
                            "temperature_c": round(temp + 3.0 * math.sin((hour - 9) / 24.0 * 2 * math.pi), 1),
                            "is_holiday": is_holiday,
                            "passenger_count": pax,
                        }
                    )
        return pd.DataFrame(rows)

    @staticmethod
    def _compute_baselines(
        df: pd.DataFrame,
    ) -> Tuple[Dict[Tuple[int, int], float], Dict[Tuple[int, int], float], float]:
        global_mean = float(df["passenger_count"].mean()) if len(df) else 65.0
        r_grp = df.groupby(["route_id", "hour_of_day"])["passenger_count"].mean()
        s_grp = df.groupby(["stop_id", "hour_of_day"])["passenger_count"].mean()
        route_hour = {(int(r), int(h)): float(v) for (r, h), v in r_grp.items()}
        stop_hour = {(int(s), int(h)): float(v) for (s, h), v in s_grp.items()}
        return route_hour, stop_hour, global_mean

    @staticmethod
    def _attach_history_and_lag(
        df: pd.DataFrame,
        route_hour_base: Dict[Tuple[int, int], float],
        stop_hour_base: Dict[Tuple[int, int], float],
        global_mean: float,
    ) -> pd.DataFrame:
        out = df.sort_values(["route_id", "timestamp"]).copy()
        out["previous_demand"] = out.groupby("route_id")["passenger_count"].shift(1)
        # Backfill initial row with its route baseline at prior hour
        def _hist_val(row: pd.Series) -> float:
            r_val = route_hour_base.get((int(row["route_id"]), int(row["hour_of_day"])))
            s_val = stop_hour_base.get((int(row["stop_id"]), int(row["hour_of_day"])))
            if r_val is not None and s_val is not None:
                return 0.65 * r_val + 0.35 * s_val
            return r_val if r_val is not None else (s_val if s_val is not None else global_mean)

        out["historical_avg_demand"] = out.apply(_hist_val, axis=1)
        out["previous_demand"] = out["previous_demand"].fillna(out["historical_avg_demand"])
        return out.sort_values("timestamp").reset_index(drop=True)

    @staticmethod
    def _engineer_dataframe(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        h_rad = 2.0 * math.pi * out["hour_of_day"] / 24.0
        out["hour_sin"] = np.sin(h_rad)
        out["hour_cos"] = np.cos(h_rad)
        out["hour_sin2"] = np.sin(2.0 * h_rad)
        out["hour_cos2"] = np.cos(2.0 * h_rad)
        out["is_weekend"] = (out["day_of_week"] >= 5).astype(int)
        out["is_peak_hour"] = out["hour_of_day"].isin(list(PEAK_HOURS)).astype(int)
        out["is_special_event"] = (out["event_factor"] > 1.05).astype(int)

        if "timestamp" in out.columns:
            ts_series = pd.to_datetime(out["timestamp"], utc=True)
            out["month_of_year"] = ts_series.dt.month.astype(int)
            doy = ts_series.dt.dayofyear.astype(float)
        else:
            month_series = out["month_of_year"] if "month_of_year" in out.columns else 12
            out["month_of_year"] = month_series
            doy = (out["month_of_year"] - 1) * 30.4 + 15.0

        doy_rad = 2.0 * math.pi * doy / 365.25
        out["day_of_year_sin"] = np.sin(doy_rad)
        out["day_of_year_cos"] = np.cos(doy_rad)

        out["route_id_str"] = out["route_id"].astype(str)
        out["stop_id_str"] = out["stop_id"].astype(str)
        if "stop_hub_type" not in out.columns:
            out["stop_hub_type"] = "standard"
        if "stop_base_demand_rate" not in out.columns:
            out["stop_base_demand_rate"] = 1.0
        out["is_holiday_int"] = out["is_holiday"].astype(int)
        return out

    def _build_pipeline(self) -> Pipeline:
        num_cols = [
            "hour_of_day",
            "hour_sin",
            "hour_cos",
            "hour_sin2",
            "hour_cos2",
            "day_of_week",
            "is_weekend",
            "is_peak_hour",
            "month_of_year",
            "day_of_year_sin",
            "day_of_year_cos",
            "weather_factor",
            "event_factor",
            "is_special_event",
            "temperature_c",
            "is_holiday_int",
            "stop_base_demand_rate",
            "historical_avg_demand",
            "previous_demand",
        ]
        cat_cols = ["route_id_str", "stop_id_str", "stop_hub_type"]

        preprocessor = ColumnTransformer(
            transformers=[
                ("num", StandardScaler(), num_cols),
                ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
            ]
        )
        regressor = XGBRegressor(
            n_estimators=180,
            max_depth=5,
            learning_rate=0.07,
            subsample=0.9,
            colsample_bytree=0.9,
            reg_lambda=1.5,
            random_state=42,
            n_jobs=2,
        )
        return Pipeline([("prep", preprocessor), ("xgb", regressor)])

    def train(self, db: Session) -> Dict[str, Any]:
        routes = db.query(TransitRoute).order_by(TransitRoute.id).all()
        stops = db.query(TransitStop).order_by(TransitStop.id).all()
        if not routes:
            raise ValueError("No transit routes available in database to train XGBoost model.")

        stops_by_id = {s.id: s for s in stops}
        self.route_ids = [r.id for r in routes]
        self.stop_ids = [s.id for s in stops]

        records = db.query(DemandRecord).order_by(DemandRecord.timestamp).all()
        if len(records) < 48:
            df = self._generate_synthetic_training_data(routes, stops)
            data_source = "synthetic_generated_fallback"
        else:
            default_sid = stops[0].id if stops else 1
            df = pd.DataFrame(
                [
                    {
                        "route_id": rec.route_id,
                        "stop_id": rec.stop_id or default_sid,
                        "stop_base_demand_rate": (
                            stops_by_id[rec.stop_id].base_demand_rate if rec.stop_id in stops_by_id else 1.0
                        ),
                        "stop_hub_type": (
                            stops_by_id[rec.stop_id].hub_type if rec.stop_id in stops_by_id else "standard"
                        ),
                        "timestamp": rec.timestamp,
                        "hour_of_day": rec.hour_of_day,
                        "day_of_week": rec.day_of_week,
                        "weather_factor": rec.weather_factor,
                        "event_factor": rec.event_factor,
                        "temperature_c": rec.temperature_c,
                        "is_holiday": rec.is_holiday,
                        "passenger_count": rec.passenger_count,
                    }
                    for rec in records
                ]
            )
            data_source = "synthetic_seeded_sample"

        df = df.sort_values("timestamp").reset_index(drop=True)
        split_idx = int(len(df) * 0.8)
        train_raw = df.iloc[:split_idx]
        tr_route_base, tr_stop_base, tr_global = self._compute_baselines(train_raw)

        feat_eval = self._engineer_dataframe(
            self._attach_history_and_lag(df, tr_route_base, tr_stop_base, tr_global)
        )
        y_eval = feat_eval["passenger_count"].values
        X_train, X_test = feat_eval.iloc[:split_idx], feat_eval.iloc[split_idx:]
        y_train, y_test = y_eval[:split_idx], y_eval[split_idx:]

        eval_pipe = self._build_pipeline()
        eval_pipe.fit(X_train, y_train)
        preds_test = np.maximum(2.0, eval_pipe.predict(X_test))

        mae = float(mean_absolute_error(y_test, preds_test))
        rmse = float(root_mean_squared_error(y_test, preds_test))
        r2 = float(r2_score(y_test, preds_test))
        mape = float(mean_absolute_percentage_error(y_test, preds_test) * 100.0)
        self.residual_std = float(np.std(y_test - preds_test))

        # Peak vs Non-Peak evaluation metrics
        peak_mask = X_test["is_peak_hour"].values == 1
        nonpeak_mask = ~peak_mask
        peak_mae = float(mean_absolute_error(y_test[peak_mask], preds_test[peak_mask])) if np.any(peak_mask) else mae
        peak_rmse = float(root_mean_squared_error(y_test[peak_mask], preds_test[peak_mask])) if np.any(peak_mask) else rmse
        nonpeak_mae = float(mean_absolute_error(y_test[nonpeak_mask], preds_test[nonpeak_mask])) if np.any(nonpeak_mask) else mae
        nonpeak_rmse = float(root_mean_squared_error(y_test[nonpeak_mask], preds_test[nonpeak_mask])) if np.any(nonpeak_mask) else rmse

        # Fit final production XGBoost pipeline on 100% of records
        self.route_hour_baseline, self.stop_hour_baseline, self.global_baseline = self._compute_baselines(df)
        feat_full = self._engineer_dataframe(
            self._attach_history_and_lag(df, self.route_hour_baseline, self.stop_hour_baseline, self.global_baseline)
        )
        y_full = feat_full["passenger_count"].values
        prod_pipe = self._build_pipeline()
        prod_pipe.fit(feat_full, y_full)
        self.pipeline = prod_pipe
        self.loaded_from_artifact = False

        # Extract feature importances cleanly
        prep = prod_pipe.named_steps["prep"]
        xgb_model = prod_pipe.named_steps["xgb"]
        feat_names = list(prep.get_feature_names_out())
        importances = xgb_model.feature_importances_
        paired = sorted(
            [
                {
                    "feature": (
                        name.replace("num__", "")
                        .replace("cat__route_id_str_", "route_")
                        .replace("cat__stop_id_str_", "stop_")
                        .replace("cat__stop_hub_type_", "hub_")
                    ),
                    "importance": round(float(imp), 4),
                }
                for name, imp in zip(feat_names, importances)
            ],
            key=lambda d: d["importance"],
            reverse=True,
        )[:12]
        self.feature_importances = paired

        self.trained_at = datetime.now(timezone.utc).isoformat()
        self.metrics = {
            "model_type": "XGBoost Regressor + Scikit-learn Preprocessing Pipeline",
            "training_samples": int(len(y_full)),
            "train_split_samples": int(split_idx),
            "test_split_samples": int(len(y_full) - split_idx),
            "feature_count": int(len(feat_names)),
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "peak_mae": round(peak_mae, 2),
            "peak_rmse": round(peak_rmse, 2),
            "non_peak_mae": round(nonpeak_mae, 2),
            "non_peak_rmse": round(nonpeak_rmse, 2),
            "r2_score": round(r2, 4),
            "mape_pct": round(mape, 2),
            "residual_std": round(self.residual_std, 2),
            "trained_at": self.trained_at,
            "training_data_source": data_source,
            "is_synthetic_data": True,
            "data_disclaimer": (
                "Predictions are trained on a clearly labelled synthetic sample transit dataset "
                "generated for demonstration (not trained on actual APSRTC historical records)."
            ),
            "model_artifact_path": str(self._model_binary_path),
            "loaded_from_artifact": self.loaded_from_artifact,
            "feature_importances": self.feature_importances,
        }
        self.save_model()
        return self.metrics

    def save_model(self) -> str:
        """Persist trained XGBoost + Scikit-learn pipeline via joblib and JSON metadata."""
        if self.pipeline is None:
            raise ValueError("Cannot save model before training.")
        artifact = {
            "pipeline": self.pipeline,
            "route_ids": self.route_ids,
            "stop_ids": self.stop_ids,
            "metrics": self.metrics,
            "feature_importances": self.feature_importances,
            "residual_std": self.residual_std,
            "trained_at": self.trained_at,
            "route_hour_baseline": self.route_hour_baseline,
            "stop_hour_baseline": self.stop_hour_baseline,
            "global_baseline": self.global_baseline,
        }
        self._model_binary_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact, self._model_binary_path)
        meta_payload = {
            "route_ids": self.route_ids,
            "stop_ids": self.stop_ids,
            "metrics": self.metrics,
            "feature_importances": self.feature_importances,
            "residual_std": self.residual_std,
            "trained_at": self.trained_at,
        }
        self._metadata_json_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
        return str(self._model_binary_path)

    def load_model(self) -> bool:
        """Load persisted XGBoost + Scikit-learn pipeline from joblib artifact on disk."""
        if not self._model_binary_path.exists():
            return False
        artifact = joblib.load(self._model_binary_path)
        self.pipeline = artifact["pipeline"]
        self.route_ids = artifact.get("route_ids", [])
        self.stop_ids = artifact.get("stop_ids", [])
        self.metrics = artifact.get("metrics", {})
        self.feature_importances = artifact.get("feature_importances", [])
        self.residual_std = float(artifact.get("residual_std", 10.0))
        self.trained_at = artifact.get("trained_at")
        self.route_hour_baseline = artifact.get("route_hour_baseline", {})
        self.stop_hour_baseline = artifact.get("stop_hour_baseline", {})
        self.global_baseline = float(artifact.get("global_baseline", 65.0))
        self.loaded_from_artifact = True
        self.metrics["loaded_from_artifact"] = True
        return True

    def _ensure_trained(self, db: Session) -> None:
        db_route_ids = [r.id for r in db.query(TransitRoute).order_by(TransitRoute.id).all()]
        db_stop_ids = [s.id for s in db.query(TransitStop).order_by(TransitStop.id).all()]
        if self.pipeline is None:
            if self.load_model() and self.route_ids == db_route_ids and self.stop_ids == db_stop_ids:
                return
            self.train(db)
        elif self.route_ids != db_route_ids or self.stop_ids != db_stop_ids:
            self.train(db)

    def _predict_single_row(
        self,
        route_id: int,
        stop: Optional[TransitStop],
        hour: int,
        day_of_week: int,
        month_of_year: int,
        weather_factor: float,
        event_factor: float,
        temperature_c: float,
        is_holiday: bool,
        prev_demand: float,
    ) -> float:
        sid = stop.id if stop else (self.stop_ids[0] if self.stop_ids else 1)
        r_base = self.route_hour_baseline.get((route_id, hour))
        s_base = self.stop_hour_baseline.get((sid, hour))
        hist_avg = (
            0.65 * r_base + 0.35 * s_base
            if (r_base is not None and s_base is not None)
            else (r_base if r_base is not None else (s_base if s_base is not None else self.global_baseline))
        )
        df_row = pd.DataFrame(
            [
                {
                    "route_id": route_id,
                    "stop_id": sid,
                    "stop_base_demand_rate": stop.base_demand_rate if stop else 1.0,
                    "stop_hub_type": stop.hub_type if stop else "standard",
                    "hour_of_day": hour,
                    "day_of_week": day_of_week,
                    "month_of_year": month_of_year,
                    "weather_factor": weather_factor,
                    "event_factor": event_factor,
                    "temperature_c": temperature_c + 3.0 * math.sin((hour - 9.0) / 24.0 * 2.0 * math.pi),
                    "is_holiday": is_holiday,
                    "historical_avg_demand": hist_avg,
                    "previous_demand": prev_demand,
                }
            ]
        )
        feat_row = self._engineer_dataframe(df_row)
        raw = max(4.0, float(self.pipeline.predict(feat_row)[0]))
        if weather_factor > 1.3 or event_factor > 1.4:
            scale = (0.65 + 0.35 * weather_factor) * (0.7 + 0.3 * event_factor)
            raw = max(4.0, raw * scale)
        return raw

    def predict_24h(
        self,
        db: Session,
        route_id: Optional[int] = None,
        stop_id: Optional[int] = None,
        day_of_week: int = 1,
        month_of_year: int = 12,
        weather_factor: float = 1.0,
        event_factor: float = 1.0,
        special_event: bool = False,
        temperature_c: float = 22.0,
        is_holiday: bool = False,
    ) -> Dict[str, Any]:
        self._ensure_trained(db)
        eff_event = max(event_factor, 1.35) if special_event else event_factor

        all_routes = db.query(TransitRoute).filter(TransitRoute.is_active == True).order_by(TransitRoute.id).all()
        routes = [r for r in all_routes if route_id is None or r.id == route_id]
        all_stops = db.query(TransitStop).order_by(TransitStop.code).all()
        stops_by_id = {s.id: s for s in all_stops}

        selected_stop = stops_by_id.get(stop_id) if stop_id is not None else None
        forecasts = []
        hourly_totals = np.zeros(24, dtype=float)
        ci = 1.96 * self.residual_std

        for r in routes:
            seq = r.stop_sequence_json or []
            ref_stop = selected_stop or (stops_by_id.get(seq[0]) if seq else (all_stops[0] if all_stops else None))
            prev_val = self.route_hour_baseline.get((r.id, 23), self.global_baseline * 0.25)
            hourly_points = []
            preds = []
            for h in range(24):
                pred = self._predict_single_row(
                    route_id=r.id,
                    stop=ref_stop,
                    hour=h,
                    day_of_week=day_of_week,
                    month_of_year=month_of_year,
                    weather_factor=weather_factor,
                    event_factor=eff_event,
                    temperature_c=temperature_c,
                    is_holiday=is_holiday,
                    prev_demand=prev_val,
                )
                prev_val = pred
                val = round(pred, 1)
                preds.append(val)
                hourly_totals[h] += val
                hourly_points.append(
                    {
                        "hour": h,
                        "predicted": val,
                        "lower_95": round(max(2.0, val - ci), 1),
                        "upper_95": round(val + ci, 1),
                        "period_type": "Peak" if h in PEAK_HOURS else "Non-Peak",
                    }
                )

            preds_arr = np.array(preds)
            peak_idx = int(np.argmax(preds_arr))
            peak_vals = [preds[h] for h in range(24) if h in PEAK_HOURS]
            offpeak_vals = [preds[h] for h in range(24) if h not in PEAK_HOURS]
            forecasts.append(
                {
                    "route_id": r.id,
                    "route_code": r.code,
                    "route_name": r.name,
                    "color": r.color,
                    "daily_total": int(round(np.sum(preds_arr))),
                    "peak_hour": peak_idx,
                    "peak_demand": round(float(preds_arr[peak_idx]), 1),
                    "peak_hours_avg": round(float(np.mean(peak_vals)), 1) if peak_vals else 0.0,
                    "offpeak_hours_avg": round(float(np.mean(offpeak_vals)), 1) if offpeak_vals else 0.0,
                    "hourly": hourly_points,
                }
            )

        # Individual Stop Predictions across key time slots (plus selected stop full 24h)
        target_stops = [selected_stop] if selected_stop else all_stops
        sample_hours = [6, 8, 12, 18, 21]
        stop_predictions: List[Dict[str, Any]] = []
        stop_routes_lookup: Dict[int, TransitRoute] = {}
        for r in all_routes:
            for sid in (r.stop_sequence_json or []):
                stop_routes_lookup.setdefault(sid, r)

        for st in target_stops:
            if not st:
                continue
            r_for_stop = next((r for r in routes if st.id in (r.stop_sequence_json or [])), None) or stop_routes_lookup.get(st.id) or (routes[0] if routes else None)
            if not r_for_stop:
                continue
            for hr in sample_hours:
                prev_h = (hr - 1) % 24
                prev_est = self.stop_hour_baseline.get((st.id, prev_h), self.route_hour_baseline.get((r_for_stop.id, prev_h), self.global_baseline * 0.6))
                val = self._predict_single_row(
                    route_id=r_for_stop.id,
                    stop=st,
                    hour=hr,
                    day_of_week=day_of_week,
                    month_of_year=month_of_year,
                    weather_factor=weather_factor,
                    event_factor=eff_event,
                    temperature_c=temperature_c,
                    is_holiday=is_holiday,
                    prev_demand=prev_est,
                )
                stop_predictions.append(
                    {
                        "stop_id": st.id,
                        "stop_code": st.code,
                        "stop_name": st.name,
                        "route_code": r_for_stop.code,
                        "hour": hr,
                        "time": f"{hr:02d}:00",
                        "predicted_passengers": int(round(val)),
                        "period_type": "Peak" if hr in PEAK_HOURS else "Non-Peak",
                        "hub_type": st.hub_type,
                        "demand_rate": st.base_demand_rate,
                    }
                )

        # Time Slot & Peak vs Non-Peak Summaries
        time_slot_summary = []
        for slot_name, window, hrs, kind in TIME_SLOTS:
            slot_vals = [float(hourly_totals[h]) for h in hrs]
            time_slot_summary.append(
                {
                    "slot_name": slot_name,
                    "time_window": window,
                    "period_type": "Peak" if kind == "peak" else "Non-Peak",
                    "total_predicted": int(round(sum(slot_vals))),
                    "hourly_avg": round(sum(slot_vals) / max(1, len(slot_vals)), 1),
                }
            )

        peak_hrs_vals = [float(hourly_totals[h]) for h in range(24) if h in PEAK_HOURS]
        nonpeak_hrs_vals = [float(hourly_totals[h]) for h in range(24) if h not in PEAK_HOURS]
        peak_vs_nonpeak = {
            "peak_hours": sorted(PEAK_HOURS),
            "peak_total": int(round(sum(peak_hrs_vals))),
            "peak_hourly_avg": round(sum(peak_hrs_vals) / max(1, len(peak_hrs_vals)), 1),
            "non_peak_total": int(round(sum(nonpeak_hrs_vals))),
            "non_peak_hourly_avg": round(sum(nonpeak_hrs_vals) / max(1, len(nonpeak_hrs_vals)), 1),
            "peak_to_offpeak_ratio": round(
                (sum(peak_hrs_vals) / max(1, len(peak_hrs_vals)))
                / max(1.0, sum(nonpeak_hrs_vals) / max(1, len(nonpeak_hrs_vals))),
                2,
            ),
        }

        hist_records = db.query(DemandRecord).filter(DemandRecord.day_of_week == day_of_week).all()
        hist_by_hour: Dict[int, List[int]] = {h: [] for h in range(24)}
        target_ids = {r.id for r in routes}
        for rec in hist_records:
            if rec.route_id in target_ids and (stop_id is None or rec.stop_id == stop_id):
                hist_by_hour[rec.hour_of_day].append(rec.passenger_count)

        hist_curve = []
        for h in range(24):
            vals = hist_by_hour[h]
            hist_curve.append(round(float(np.mean(vals)) * len(routes), 1) if vals else 0.0)

        return {
            "metrics": self.metrics,
            "scenario": {
                "route_id": route_id,
                "stop_id": stop_id,
                "day_of_week": day_of_week,
                "is_weekend": day_of_week >= 5,
                "month_of_year": month_of_year,
                "weather_factor": weather_factor,
                "event_factor": eff_event,
                "special_event": special_event or (eff_event > 1.05),
                "temperature_c": temperature_c,
                "is_holiday": is_holiday,
            },
            "network_hourly_predicted": [round(float(x), 1) for x in hourly_totals],
            "network_hourly_historical": hist_curve,
            "total_predicted_daily_passengers": int(round(np.sum(hourly_totals))),
            "routes": forecasts,
            "stop_predictions": stop_predictions,
            "time_slot_summary": time_slot_summary,
            "peak_vs_nonpeak": peak_vs_nonpeak,
        }


forecaster = XGBoostDemandForecaster()
