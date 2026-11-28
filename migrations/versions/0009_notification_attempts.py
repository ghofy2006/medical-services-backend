from alembic import op
import sqlalchemy as sa

revision = "0009_notification_attempts"
down_revision = "0008_doctor_sector_model"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("notification_queue", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("notification_queue", "attempts")
