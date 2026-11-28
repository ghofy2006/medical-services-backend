"""Complete high-priority directory, weekly hours, privacy and chatbot foundations.

Revision ID: 0004_cdd_features
Revises: 0003_appt_overlap
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_cdd_features"
down_revision = "0003_appt_overlap"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("pharmacies", sa.Column("services", sa.Text(), nullable=True))
    op.add_column("doctors", sa.Column("sector", sa.String(20), nullable=True))
    op.add_column("doctors", sa.Column("teleconsultation_available", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_check_constraint("ck_doctors_sector", "doctors", "sector IS NULL OR sector IN ('sector_1', 'sector_2', 'conventionne', 'non_conventionne')")

    op.create_table(
        "professional_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=True),
        sa.Column("pharmacy_id", sa.String(36), sa.ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=True),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("opens_at", sa.Time(), nullable=True),
        sa.Column("closes_at", sa.Time(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("((CASE WHEN doctor_id IS NOT NULL THEN 1 ELSE 0 END) + (CASE WHEN pharmacy_id IS NOT NULL THEN 1 ELSE 0 END)) = 1", name="ck_schedule_exactly_one_owner"),
        sa.CheckConstraint("weekday >= 0 AND weekday <= 6", name="ck_schedule_weekday"),
        sa.CheckConstraint("is_closed OR (opens_at IS NOT NULL AND closes_at IS NOT NULL AND closes_at > opens_at)", name="ck_schedule_valid_hours"),
    )
    op.create_index("ix_professional_schedules_doctor_id", "professional_schedules", ["doctor_id"])
    op.create_index("ix_professional_schedules_pharmacy_id", "professional_schedules", ["pharmacy_id"])
    op.create_index("uq_doctor_schedule_weekday", "professional_schedules", ["doctor_id", "weekday"], unique=True, postgresql_where=sa.text("doctor_id IS NOT NULL"))
    op.create_index("uq_pharmacy_schedule_weekday", "professional_schedules", ["pharmacy_id", "weekday"], unique=True, postgresql_where=sa.text("pharmacy_id IS NOT NULL"))

    op.create_table("privacy_consents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("consent_type", sa.String(80), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_privacy_consents_user_id", "privacy_consents", ["user_id"])

    op.create_table("audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource", sa.String(255), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table("medical_knowledge_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("locale", sa.String(5), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=False),
        sa.Column("specialist", sa.String(160), nullable=True),
        sa.Column("emergency", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("committee_reference", sa.String(160), nullable=True),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_knowledge_status"),
        sa.CheckConstraint("locale IN ('fr', 'ar', 'en')", name="ck_knowledge_locale"))
    op.create_index("ix_medical_knowledge_entries_locale", "medical_knowledge_entries", ["locale"])
    op.create_index("ix_medical_knowledge_entries_status", "medical_knowledge_entries", ["status"])

    op.create_table("chat_conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("locale", sa.String(5), nullable=False, server_default="fr"),
        sa.Column("consented_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_chat_conversations_user_id", "chat_conversations", ["user_id"])
    op.create_table("chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conversation_id", sa.String(36), sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])

    op.create_table("notification_queue",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel", sa.String(10), nullable=False),
        sa.Column("recipient", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(200), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.CheckConstraint("channel IN ('email', 'sms')", name="ck_notification_channel"),
        sa.CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_notification_status"))
    op.create_index("ix_notification_queue_user_id", "notification_queue", ["user_id"])
    op.create_index("ix_notification_queue_scheduled_at", "notification_queue", ["scheduled_at"])
    op.create_index("ix_notification_queue_status", "notification_queue", ["status"])


def downgrade() -> None:
    op.drop_table("notification_queue")
    op.drop_table("chat_messages")
    op.drop_table("chat_conversations")
    op.drop_table("medical_knowledge_entries")
    op.drop_table("audit_logs")
    op.drop_table("privacy_consents")
    op.drop_table("professional_schedules")
    op.drop_constraint("ck_doctors_sector", "doctors", type_="check")
    op.drop_column("pharmacies", "services")
    op.drop_column("doctors", "teleconsultation_available")
    op.drop_column("doctors", "sector")
    op.drop_column("users", "totp_enabled")
    op.drop_column("users", "totp_secret_encrypted")
