"""Add category and route_id columns to notifications table."""

from alembic import op
import sqlalchemy as sa


revision = "0007_notification_category"
down_revision = "0006_rescheduling_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.add_column(sa.Column("category", sa.String(length=48), nullable=False, server_default="general"))
        batch_op.add_column(sa.Column("route_id", sa.Integer(), nullable=True))
    op.create_index("ix_notifications_category", "notifications", ["category"])


def downgrade() -> None:
    op.drop_index("ix_notifications_category", table_name="notifications")
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.drop_column("route_id")
        batch_op.drop_column("category")
