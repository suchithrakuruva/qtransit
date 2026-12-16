"""Normalized PostgreSQL schema completion: admins, identity_verifications, route_stops, driver_assignments, schedules, occupancy_records, quantum_experiments & canonical views."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008_normalized_pg_schema"
down_revision: Union[str, None] = "0007_notification_category"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("admin_code", sa.String(32), nullable=False, unique=True),
        sa.Column("department", sa.String(64), nullable=False, server_default="Transit Control & Operations"),
        sa.Column("designation", sa.String(64), nullable=False, server_default="Transport Administrator"),
        sa.Column("access_level", sa.String(32), nullable=False, server_default="full_control"),
        sa.Column("is_super_admin", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_admins_user_id", "admins", ["user_id"], unique=True)

    op.create_table(
        "route_stops",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence_order", sa.Integer(), nullable=False),
        sa.Column("distance_from_prev_km", sa.Float(), nullable=False, server_default="0"),
        sa.Column("estimated_segment_min", sa.Float(), nullable=False, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("route_id", "sequence_order", name="uq_route_stops_sequence"),
        sa.CheckConstraint("sequence_order >= 1", name="ck_route_stops_seq_pos"),
    )
    op.create_index("ix_route_stops_route_stop", "route_stops", ["route_id", "stop_id"])

    op.create_table(
        "driver_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("shift_type", sa.String(32), nullable=False, server_default="morning"),
        sa.Column("assignment_status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_driver_assignments_driver_status", "driver_assignments", ["driver_id", "assignment_status"])

    op.create_table(
        "identity_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("drivers.id", ondelete="CASCADE"), nullable=True),
        sa.Column("passenger_id", sa.Integer(), sa.ForeignKey("passenger_profiles.id", ondelete="CASCADE"), nullable=True),
        sa.Column("entity_type", sa.String(32), nullable=False, server_default="driver"),
        sa.Column("verification_method", sa.String(48), nullable=False),
        sa.Column("provider_name", sa.String(96), nullable=False, server_default="mock_dev_simulator"),
        sa.Column("masked_reference", sa.String(64), nullable=True),
        sa.Column("reference_hash", sa.String(128), nullable=True),
        sa.Column("status", sa.String(48), nullable=False, server_default="simulated_verified"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_identity_verif_entity", "identity_verifications", ["entity_type", "verification_method"])

    op.create_table(
        "schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("optimization_run_id", sa.Integer(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=True, unique=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("schedule_date", sa.String(32), nullable=False),
        sa.Column("start_hour", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("end_hour", sa.Integer(), nullable=False, server_default="22"),
        sa.Column("min_turnaround_min", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("start_hour >= 0 AND start_hour <= 23", name="ck_schedule_start_hr"),
        sa.CheckConstraint("end_hour >= 0 AND end_hour <= 23", name="ck_schedule_end_hr"),
    )
    op.create_index("ix_schedules_date", "schedules", ["schedule_date"])

    op.create_table(
        "occupancy_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("bus_vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("schedule_trips.id", ondelete="SET NULL"), nullable=True),
        sa.Column("stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True),
        sa.Column("estimated_passengers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bus_capacity", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("occupancy_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("crowd_level", sa.String(16), nullable=False, server_default="Low"),
        sa.Column("is_sensor_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="simulated_model"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("bus_capacity > 0", name="ck_occ_cap_pos"),
        sa.CheckConstraint("occupancy_pct >= 0 AND occupancy_pct <= 100", name="ck_occ_pct_range"),
    )
    op.create_index("ix_occupancy_bus_time", "occupancy_records", ["bus_id", "recorded_at"])

    op.create_table(
        "quantum_experiments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("optimization_run_id", sa.Integer(), sa.ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("problem_label", sa.String(128), nullable=False),
        sa.Column("num_buses", sa.Integer(), nullable=False),
        sa.Column("num_routes", sa.Integer(), nullable=False),
        sa.Column("num_binary_vars", sa.Integer(), nullable=False),
        sa.Column("num_qubits", sa.Integer(), nullable=False),
        sa.Column("qaoa_reps", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("classical_optimizer", sa.String(32), nullable=False, server_default="COBYLA"),
        sa.Column("simulator_backend", sa.String(64), nullable=False, server_default="Qiskit StatevectorSampler"),
        sa.Column("quantum_status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("qubo_formulation_json", sa.JSON(), nullable=False),
        sa.Column("classical_objective", sa.Float(), nullable=False, server_default="0"),
        sa.Column("classical_time_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("classical_violations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quantum_objective", sa.Float(), nullable=True),
        sa.Column("quantum_time_ms", sa.Float(), nullable=True),
        sa.Column("quantum_violations", sa.Integer(), nullable=True),
        sa.Column("optimality_gap_pct", sa.Float(), nullable=True),
        sa.Column("best_bitstring", sa.String(64), nullable=True),
        sa.Column("convergence_trace_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )

    for tbl in ("transit_stops", "transit_routes", "bus_vehicles"):
        with op.batch_alter_table(tbl) as batch_op:
            batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")))

    with op.batch_alter_table("schedule_trips") as batch_op:
        batch_op.add_column(sa.Column("schedule_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_schedule_trips_schedule_id",
            "schedules",
            ["schedule_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")))

    with op.batch_alter_table("passenger_favourite_routes") as batch_op:
        batch_op.create_unique_constraint("uq_passenger_favourite_user_route", ["user_id", "route_id"])

    # Canonical SQL views aligning logical names to underlying tables
    canonical_views = [
        ("passengers", "passenger_profiles"),
        ("buses", "bus_vehicles"),
        ("routes", "transit_routes"),
        ("bus_stops", "transit_stops"),
        ("passenger_demand", "demand_records"),
        ("fuel_records", "fuel_logs"),
        ("trips", "schedule_trips"),
        ("rescheduling_history", "rescheduling_events"),
        ("optimization_results", "optimization_runs"),
        ("favourite_routes", "passenger_favourite_routes"),
    ]
    for view_name, target_tbl in canonical_views:
        op.execute(f"CREATE VIEW IF NOT EXISTS {view_name} AS SELECT * FROM {target_tbl}")


def downgrade() -> None:
    for view_name in (
        "favourite_routes", "optimization_results", "rescheduling_history", "trips",
        "fuel_records", "passenger_demand", "bus_stops", "routes", "buses", "passengers",
    ):
        op.execute(f"DROP VIEW IF EXISTS {view_name}")

    with op.batch_alter_table("passenger_favourite_routes") as batch_op:
        batch_op.drop_constraint("uq_passenger_favourite_user_route", type_="unique")
    with op.batch_alter_table("schedule_trips") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_constraint("fk_schedule_trips_schedule_id", type_="foreignkey")
        batch_op.drop_column("schedule_id")
    for tbl in ("bus_vehicles", "transit_routes", "transit_stops"):
        with op.batch_alter_table(tbl) as batch_op:
            batch_op.drop_column("created_at")

    op.drop_table("quantum_experiments")
    op.drop_index("ix_occupancy_bus_time", table_name="occupancy_records")
    op.drop_table("occupancy_records")
    op.drop_index("ix_schedules_date", table_name="schedules")
    op.drop_table("schedules")
    op.drop_index("ix_identity_verif_entity", table_name="identity_verifications")
    op.drop_table("identity_verifications")
    op.drop_index("ix_driver_assignments_driver_status", table_name="driver_assignments")
    op.drop_table("driver_assignments")
    op.drop_index("ix_route_stops_route_stop", table_name="route_stops")
    op.drop_table("route_stops")
    op.drop_index("ix_admins_user_id", table_name="admins")
    op.drop_table("admins")
