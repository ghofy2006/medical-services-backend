from alembic import op

revision = "0006_drop_pharm_idx"
down_revision = "0005_created_at_nn"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("ix_pharmacies_location", table_name="pharmacies")


def downgrade():
    op.create_index(
        "ix_pharmacies_location",
        "pharmacies",
        ["location"],
        postgresql_using="gist",
    )
