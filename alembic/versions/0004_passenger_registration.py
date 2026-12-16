"""Add passenger registration fields (personal, optional identity, mobile OTP, photo).

Revision ID: 0004_passenger_registration
Revises: 0003_notifications
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_passenger_registration"
down_revision: Union[str, None] = "0003_notifications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    cols = [
        ("date_of_birth", sa.String(32), True, None),
        ("gender", sa.String(32), True, None),
        ("phone", sa.String(32), True, None),
        ("email", sa.String(128), True, None),
        ("residential_address", sa.Text(), True, None),
        ("optional_id_type", sa.String(64), True, None),
        ("optional_id_masked", sa.String(64), True, None),
        ("emergency_contact", sa.String(64), True, None),
        ("profile_photo_url", sa.Text(), True, None),
        ("mobile_otp_verified", sa.Boolean(), False, sa.true()),
        ("created_at", sa.DateTime(timezone=True), False, sa.text("CURRENT_TIMESTAMP")),
    ]
    with op.batch_alter_table("passenger_profiles") as batch_op:
        for name, col_type, nullable, default in cols:
            kwargs = {"nullable": nullable}
            if default is not None:
                kwargs["server_default"] = default
            batch_op.add_column(sa.Column(name, col_type, **kwargs))


def downgrade() -> None:
    with op.batch_alter_table("passenger_profiles") as batch_op:
        for name in [
            "created_at", "mobile_otp_verified", "profile_photo_url", "emergency_contact",
            "optional_id_masked", "optional_id_type", "residential_address", "email",
            "phone", "gender", "date_of_birth",
        ]:
            batch_op.drop_column(name)
