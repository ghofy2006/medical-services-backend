from alembic import op
import sqlalchemy as sa

revision = "0008_doctor_sector_model"
down_revision = "0006_drop_pharm_idx"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_doctors_sector", "doctors", type_="check")
    op.execute("UPDATE doctors SET sector = NULL WHERE sector = 'conventionne'")
    op.create_check_constraint(
        "ck_doctors_sector", "doctors",
        "sector IS NULL OR sector IN ('sector_1', 'sector_2', 'non_conventionne')",
    )


def downgrade():
    op.drop_constraint("ck_doctors_sector", "doctors", type_="check")
    op.create_check_constraint(
        "ck_doctors_sector", "doctors",
        "sector IS NULL OR sector IN ('sector_1', 'sector_2', 'conventionne', 'non_conventionne')",
    )
