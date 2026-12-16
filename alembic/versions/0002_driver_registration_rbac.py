"""Add driver registration, masked identity verification, and approval columns.

Revision ID: 0002_driver_registration
Revises: 0001_initial
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_driver_registration"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    cols = [
        ("date_of_birth", sa.String(32), True, None),
        ("gender", sa.String(32), True, None),
        ("email", sa.String(128), True, None),
        ("residential_address", sa.Text(), True, None),
        ("mobile_otp_verified", sa.Boolean(), False, sa.true()),
        ("aadhaar_masked", sa.String(32), True, None),
        ("aadhaar_ref_hash", sa.String(128), True, None),
        ("aadhaar_verification_provider", sa.String(64), False, "mock_dev_simulator"),
        ("aadhaar_verification_status", sa.String(64), False, "simulated_verified"),
        ("identity_verification_date", sa.DateTime(timezone=True), True, None),
        ("license_issuing_authority", sa.String(128), True, None),
        ("license_expiry_date", sa.String(32), True, None),
        ("license_verification_status", sa.String(64), False, "simulated_verified"),
        ("commercial_transport_authorized", sa.Boolean(), False, sa.true()),
        ("assigned_bus_number", sa.String(32), True, None),
        ("bus_registration_number", sa.String(32), True, None),
        ("bus_type", sa.String(32), True, None),
        ("assigned_route_code", sa.String(16), True, None),
        ("depot_division", sa.String(64), True, "Central Metro Depot"),
        ("employment_status", sa.String(32), False, "full_time"),
        ("emergency_contact", sa.String(64), True, None),
        ("profile_photo_url", sa.Text(), True, None),
        ("approval_status", sa.String(32), False, "approved"),
        ("rejection_reason", sa.Text(), True, None),
        ("approved_by_id", sa.Integer(), True, None),
        ("approved_at", sa.DateTime(timezone=True), True, None),
        ("created_at", sa.DateTime(timezone=True), False, sa.text("CURRENT_TIMESTAMP")),
    ]
    with op.batch_alter_table("drivers") as batch_op:
        for name, col_type, nullable, default in cols:
            kwargs = {"nullable": nullable}
            if default is not None:
                kwargs["server_default"] = default if isinstance(default, str) else default
            batch_op.add_column(sa.Column(name, col_type, **kwargs))


def downgrade() -> None:
    with op.batch_alter_table("drivers") as batch_op:
        for name in [
            "created_at", "approved_at", "approved_by_id", "rejection_reason", "approval_status",
            "profile_photo_url", "emergency_contact", "employment_status", "depot_division",
            "assigned_route_code", "bus_type", "bus_registration_number", "assigned_bus_number",
            "commercial_transport_authorized", "license_verification_status", "license_expiry_date",
            "license_issuing_authority", "identity_verification_date", "aadhaar_verification_status",
            "aadhaar_verification_provider", "aadhaar_ref_hash", "aadhaar_masked", "mobile_otp_verified",
            "residential_address", "email", "gender", "date_of_birth",
        ]:
            batch_op.drop_column(name)
