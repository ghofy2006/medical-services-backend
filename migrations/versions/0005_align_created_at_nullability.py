"""Align created_at nullability with ORM models.

Revision ID: 0005_created_at_nn
Revises: 0004_cdd_features
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_created_at_nn"
down_revision = "0004_cdd_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "users", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.alter_column(
        "appointments", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.alter_column(
        "reviews", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "reviews", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )
    op.alter_column(
        "appointments", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )
    op.alter_column(
        "users", "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )
