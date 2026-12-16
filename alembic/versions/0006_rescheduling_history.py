"""Add rolling-horizon rescheduling_events history table.

Revision ID: 0006_rescheduling_history
Revises: 0005_passenger_dashboard
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_rescheduling_history"
down_revision: Union[str, None] = "0005_passenger_dashboard"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rescheduling_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trigger_type", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("horizon_start_hour", sa.Integer(), nullable=False),
        sa.Column("old_run_id", sa.Integer(), nullable=True),
        sa.Column("new_run_id", sa.Integer(), sa.ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("affected_buses_json", sa.JSON(), nullable=False),
        sa.Column("affected_routes_json", sa.JSON(), nullable=False),
        sa.Column("preserved_completed_count", sa.Integer(), nullable=False),
        sa.Column("reoptimized_trips_count", sa.Integer(), nullable=False),
        sa.Column("old_timetable_json", sa.JSON(), nullable=False),
        sa.Column("new_timetable_json", sa.JSON(), nullable=False),
        sa.Column("passenger_impact_json", sa.JSON(), nullable=False),
        sa.Column("cost_before", sa.Float(), nullable=False),
        sa.Column("cost_after", sa.Float(), nullable=False),
        sa.Column("cost_delta", sa.Float(), nullable=False),
        sa.Column("cost_change_pct", sa.Float(), nullable=False),
        sa.Column("notifications_sent_count", sa.Integer(), nullable=False),
        sa.Column("triggered_by", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("rescheduling_events")
