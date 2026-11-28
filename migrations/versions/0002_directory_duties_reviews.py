"""Add directory details, pharmacy duty calendar and moderated reviews.

Revision ID: 0002_directory_duties_reviews
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_directory_duties_reviews"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("doctors", sa.Column("diplomas", sa.Text(), nullable=True))
    op.add_column("doctors", sa.Column("photo", sa.String(length=500), nullable=True))
    op.add_column("pharmacies", sa.Column("owner_user_id", sa.String(length=36), nullable=True))
    op.create_foreign_key("fk_pharmacies_owner_user_id_users", "pharmacies", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_pharmacies_owner_user_id", "pharmacies", ["owner_user_id"])
    op.add_column("pharmacies", sa.Column("itinerary", sa.Text(), nullable=True))
    op.add_column("pharmacies", sa.Column("photo", sa.String(length=500), nullable=True))
    op.create_table("pharmacy_duties",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("pharmacy_id", sa.String(length=36), sa.ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("region", sa.String(length=100), nullable=False),
        sa.Column("duty_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_pharmacy_duties_pharmacy_id", "pharmacy_duties", ["pharmacy_id"])
    op.create_index("ix_pharmacy_duties_region", "pharmacy_duties", ["region"])
    op.create_index("ix_pharmacy_duties_region_date", "pharmacy_duties", ["region", "duty_date"])
    review_status = sa.Enum("pending", "published", "rejected", name="reviewstatus", create_type=False)
    review_status.create(op.get_bind(), checkfirst=True)
    op.create_table("reviews",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("patient_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doctor_id", sa.String(length=36), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", review_status, nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_index("ix_reviews_patient_id", "reviews", ["patient_id"])
    op.create_index("ix_reviews_doctor_id", "reviews", ["doctor_id"])
    op.create_index("ix_reviews_status", "reviews", ["status"])
    op.create_index("ix_reviews_doctor_status", "reviews", ["doctor_id", "status"])

def downgrade():
    op.drop_table("reviews")
    op.execute("DROP TYPE IF EXISTS reviewstatus")
    op.drop_table("pharmacy_duties")
    op.drop_index("ix_pharmacies_owner_user_id", table_name="pharmacies")
    op.drop_constraint("fk_pharmacies_owner_user_id_users", "pharmacies", type_="foreignkey")
    op.drop_column("pharmacies", "photo")
    op.drop_column("pharmacies", "itinerary")
    op.drop_column("pharmacies", "owner_user_id")
    op.drop_column("doctors", "photo")
    op.drop_column("doctors", "diplomas")
