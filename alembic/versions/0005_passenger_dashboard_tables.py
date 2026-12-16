"""Add passenger favourite routes, search history, and previous journeys tables.

Revision ID: 0005_passenger_dashboard
Revises: 0004_passenger_registration
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_passenger_dashboard"
down_revision: Union[str, None] = "0004_passenger_registration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "passenger_favourite_routes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("transit_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "passenger_search_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("query_type", sa.String(32), nullable=False),
        sa.Column("bus_number", sa.String(32), nullable=True),
        sa.Column("from_stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True),
        sa.Column("to_stop_id", sa.Integer(), sa.ForeignKey("transit_stops.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_stop_name", sa.String(128), nullable=True),
        sa.Column("to_stop_name", sa.String(128), nullable=True),
        sa.Column("travel_date", sa.String(32), nullable=True),
        sa.Column("preferred_time", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "passenger_journeys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("route_code", sa.String(16), nullable=False),
        sa.Column("route_name", sa.String(128), nullable=False),
        sa.Column("bus_number", sa.String(32), nullable=False),
        sa.Column("from_stop_name", sa.String(128), nullable=False),
        sa.Column("to_stop_name", sa.String(128), nullable=False),
        sa.Column("journey_date", sa.String(32), nullable=False),
        sa.Column("departure_time", sa.String(16), nullable=False),
        sa.Column("arrival_time", sa.String(16), nullable=False),
        sa.Column("fare_paid", sa.Float(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("passenger_journeys")
    op.drop_table("passenger_search_history")
    op.drop_table("passenger_favourite_routes")
