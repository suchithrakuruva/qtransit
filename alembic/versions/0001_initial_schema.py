"""Initial PostgreSQL/SQLite schema migration for QTransit UC-053.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("email", sa.String(128), nullable=False, unique=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("full_name", sa.String(128), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "otp_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("identifier", sa.String(128), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("otp_hash", sa.String(128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "transit_stops",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(16), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("zone", sa.String(64), nullable=False),
        sa.Column("hub_type", sa.String(32), nullable=False),
        sa.Column("base_demand_rate", sa.Float(), nullable=False),
        sa.Column("shelter_capacity", sa.Integer(), nullable=False),
        sa.Column("waiting_passengers", sa.Integer(), nullable=False),
    )
    op.create_table(
        "transit_routes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(16), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("color", sa.String(16), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("base_cycle_min", sa.Integer(), nullable=False),
        sa.Column("peak_headway_min", sa.Integer(), nullable=False),
        sa.Column("offpeak_headway_min", sa.Integer(), nullable=False),
        sa.Column("fare_amount", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("stop_sequence_json", sa.JSON(), nullable=False),
    )
    op.create_table(
        "bus_vehicles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fleet_number", sa.String(32), nullable=False, unique=True),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("fuel_type", sa.String(32), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("energy_pct", sa.Float(), nullable=False),
        sa.Column("cost_per_km", sa.Float(), nullable=False),
        sa.Column("fixed_daily_cost", sa.Float(), nullable=False),
        sa.Column("co2_g_per_km", sa.Float(), nullable=False),
        sa.Column("odometer_km", sa.Float(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("assigned_route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="SET NULL")),
        sa.Column("current_stop_idx", sa.Integer(), nullable=False),
        sa.Column("progress_to_next", sa.Float(), nullable=False),
        sa.Column("direction", sa.Integer(), nullable=False),
        sa.Column("current_load", sa.Integer(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("delay_min", sa.Float(), nullable=False),
    )
    op.create_table(
        "drivers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("employee_code", sa.String(32), nullable=False, unique=True),
        sa.Column("full_name", sa.String(128), nullable=False),
        sa.Column("license_number", sa.String(64), nullable=False, unique=True),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("shift_preference", sa.String(32), nullable=False),
        sa.Column("max_daily_hours", sa.Float(), nullable=False),
        sa.Column("hours_worked_today", sa.Float(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("assigned_bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="SET NULL")),
    )
    op.create_table(
        "passenger_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("card_number", sa.String(32), nullable=False, unique=True),
        sa.Column("full_name", sa.String(128), nullable=False),
        sa.Column("pass_type", sa.String(32), nullable=False),
        sa.Column("home_stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL")),
        sa.Column("work_stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL")),
        sa.Column("total_trips", sa.Integer(), nullable=False),
        sa.Column("wallet_balance", sa.Float(), nullable=False),
    )
    op.create_table(
        "fuel_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("logged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("energy_consumed", sa.Float(), nullable=False),
        sa.Column("energy_unit", sa.String(16), nullable=False),
        sa.Column("energy_cost", sa.Float(), nullable=False),
        sa.Column("co2_kg", sa.Float(), nullable=False),
    )
    op.create_table(
        "maintenance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("issue_type", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("cost", sa.Float(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("scheduled_date", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "demand_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="CASCADE")),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hour_of_day", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("passenger_count", sa.Integer(), nullable=False),
        sa.Column("weather_factor", sa.Float(), nullable=False),
        sa.Column("event_factor", sa.Float(), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=False),
        sa.Column("is_holiday", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "optimization_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("algorithm", sa.String(64), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("total_cost", sa.Float(), nullable=False),
        sa.Column("avg_wait_min", sa.Float(), nullable=False),
        sa.Column("avg_utilization_pct", sa.Float(), nullable=False),
        sa.Column("unmet_demand", sa.Float(), nullable=False),
        sa.Column("co2_kg", sa.Float(), nullable=False),
        sa.Column("qubo_variables_count", sa.Integer(), nullable=False),
        sa.Column("qubo_energy", sa.Float(), nullable=True),
        sa.Column("solve_time_ms", sa.Float(), nullable=False),
        sa.Column("convergence_history_json", sa.JSON(), nullable=False),
        sa.Column("route_allocations_json", sa.JSON(), nullable=False),
        sa.Column("comparison_baseline_json", sa.JSON(), nullable=False),
        sa.Column("quantum_experiment_json", sa.JSON(), nullable=True),
        sa.Column("is_applied", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "schedule_trips",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="SET NULL")),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("drivers.id", ondelete="SET NULL")),
        sa.Column("optimization_run_id", sa.Integer(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE")),
        sa.Column("departure_time", sa.String(16), nullable=False),
        sa.Column("arrival_time", sa.String(16), nullable=False),
        sa.Column("time_slot_hour", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("predicted_demand", sa.Integer(), nullable=False),
        sa.Column("assigned_capacity", sa.Integer(), nullable=False),
        sa.Column("utilization_pct", sa.Float(), nullable=False),
        sa.Column("headway_min", sa.Integer(), nullable=False),
        sa.Column("operational_cost", sa.Float(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
    )
    op.create_table(
        "simulation_incidents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("incident_type", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="SET NULL")),
        sa.Column("stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL")),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="SET NULL")),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("impact_factor", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "simulation_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sim_minute", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("tick_count", sa.Integer(), nullable=False),
        sa.Column("is_running", sa.Boolean(), nullable=False),
        sa.Column("speed_multiplier", sa.Float(), nullable=False),
        sa.Column("weather_factor", sa.Float(), nullable=False),
        sa.Column("event_factor", sa.Float(), nullable=False),
        sa.Column("total_passengers_served", sa.Integer(), nullable=False),
        sa.Column("total_revenue", sa.Float(), nullable=False),
        sa.Column("total_operating_cost", sa.Float(), nullable=False),
        sa.Column("total_co2_kg", sa.Float(), nullable=False),
        sa.Column("avg_wait_time_min", sa.Float(), nullable=False),
        sa.Column("on_time_pct", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource", sa.String(64), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for table in [
        "audit_logs",
        "simulation_state",
        "simulation_incidents",
        "schedule_trips",
        "optimization_runs",
        "demand_records",
        "maintenance_records",
        "fuel_logs",
        "passenger_profiles",
        "drivers",
        "bus_vehicles",
        "transit_routes",
        "transit_stops",
        "otp_codes",
        "users",
    ]:
        op.drop_table(table)
