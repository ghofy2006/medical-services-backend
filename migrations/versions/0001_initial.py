from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geography

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table("users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.Enum("patient","doctor","pharmacist","admin", name="role"), nullable=False),
        sa.Column("phone", sa.String(30)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_index("ix_users_email", "users", ["email"])
    op.create_table("specialties", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(100), nullable=False, unique=True))
    op.create_index("ix_specialties_name", "specialties", ["name"])
    op.create_table("doctors",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("specialty_id", sa.String(36), sa.ForeignKey("specialties.id")),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("clinic_address", sa.String(255), nullable=False),
        sa.Column("consultation_fee", sa.Float(), nullable=False, server_default="0"),
        sa.Column("bio", sa.Text()),
        sa.Column("languages", sa.String(255), nullable=False, server_default="French,Arabic"),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_doctors_city", "doctors", ["city"])
    op.create_table("pharmacies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(30)),
        sa.Column("opening_hours", sa.String(255)),
        sa.Column("is_on_duty", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latitude", sa.Float()), sa.Column("longitude", sa.Float()),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326)))
    op.create_index("ix_pharmacies_name", "pharmacies", ["name"])
    op.create_index("ix_pharmacies_city", "pharmacies", ["city"])
    op.create_index("ix_pharmacies_is_on_duty", "pharmacies", ["is_on_duty"])
    op.create_index("ix_pharmacies_location", "pharmacies", ["location"], postgresql_using="gist")
    op.create_table("doctor_availability",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_index("ix_doctor_availability_doctor_id", "doctor_availability", ["doctor_id"])
    op.create_table("appointments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Enum("booked","cancelled","completed", name="appointmentstatus"), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_index("uq_active_appointment_doctor_start", "appointments", ["doctor_id", "starts_at"], unique=True, postgresql_where=sa.text("status = 'booked'"))
    op.create_index("ix_appointments_patient_id", "appointments", ["patient_id"])
    op.create_index("ix_appointments_doctor_id", "appointments", ["doctor_id"])

def downgrade():
    op.drop_index("uq_active_appointment_doctor_start", table_name="appointments")
    op.drop_table("appointments")
    op.drop_table("doctor_availability")
    op.drop_index("ix_pharmacies_location", table_name="pharmacies")
    op.drop_table("pharmacies")
    op.drop_table("doctors")
    op.drop_table("specialties")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS appointmentstatus")
    op.execute("DROP TYPE IF EXISTS role")
