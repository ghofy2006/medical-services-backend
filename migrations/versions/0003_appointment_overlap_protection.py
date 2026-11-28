"""Prevent overlapping active appointments for the same doctor.

Revision ID: 0003_appointment_overlap_protection
Revises: 0002_directory_duties_reviews
Create Date: 2026-11-28
"""
from alembic import op

revision = "0003_appt_overlap"
down_revision = "0002_directory_duties_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # btree_gist is installed by migrations/env.py. Half-open ranges allow
    # back-to-back appointments (end == next start) without treating them as overlap.
    op.execute("DROP INDEX IF EXISTS uq_active_appointment_doctor_start")
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM appointments a JOIN appointments b "
        "ON a.doctor_id = b.doctor_id AND a.id < b.id "
        "AND a.status = 'booked' AND b.status = 'booked' "
        "AND tstzrange(a.starts_at, a.ends_at, '[)') && tstzrange(b.starts_at, b.ends_at, '[)')) "
        "THEN RAISE EXCEPTION 'Existing overlapping booked appointments must be resolved before migration 0003'; "
        "END IF; END $$"
    )
    op.execute(
        "ALTER TABLE appointments ADD CONSTRAINT ex_active_appointment_doctor_time_overlap "
        "EXCLUDE USING gist (doctor_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) "
        "WHERE (status = 'booked')"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE appointments DROP CONSTRAINT IF EXISTS ex_active_appointment_doctor_time_overlap")
    op.execute(
        "CREATE UNIQUE INDEX uq_active_appointment_doctor_start "
        "ON appointments (doctor_id, starts_at) WHERE status = 'booked'"
    )
