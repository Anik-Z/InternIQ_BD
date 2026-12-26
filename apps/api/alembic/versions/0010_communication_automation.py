"""Phase 12: communication and automation.

Adds notification preference and per-channel delivery tables, recruiter-student
application-scoped message threads/messages, automation run observability, and
inbox metadata (read state, category, action URL, dedupe key) on notifications.
Guarded with SQLAlchemy inspection so it also runs against databases where the
base tables predate this revision.

Revision ID: 0010_communication_automation
Revises: 0009_university_campus_integration
"""
from alembic import op
import json
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0010_communication_automation"
down_revision = "0009_university_campus_integration"
branch_labels = None
depends_on = None


def _tables(bind):
    return set(inspect(bind).get_table_names())


def _cols(bind, table):
    if table not in _tables(bind):
        return set()
    return {c["name"] for c in inspect(bind).get_columns(table)}


def _indexes(bind, table):
    if table not in _tables(bind):
        return set()
    return {i["name"] for i in inspect(bind).get_indexes(table)}


def _index(bind, table, name, columns, *, unique=False):
    if table in _tables(bind) and name not in _indexes(bind, table):
        op.create_index(name, table, columns, unique=unique)


def _backfill_plan_entitlements(bind):
    """Merge Phase 12 quota keys into pre-existing plan catalog rows."""
    if "subscription_plans" not in _tables(bind):
        return
    defaults = {
        "free": {"recruiter_messages_per_month": 20, "whatsapp_notifications_per_month": 5},
        "plus": {"recruiter_messages_per_month": 150, "whatsapp_notifications_per_month": 60},
        "pro": {"recruiter_messages_per_month": 500, "whatsapp_notifications_per_month": 300},
    }
    plans = sa.table(
        "subscription_plans",
        sa.column("id", sa.String),
        sa.column("code", sa.String),
        sa.column("entitlements", sa.JSON),
    )
    for row in bind.execute(sa.select(plans.c.id, plans.c.code, plans.c.entitlements)).fetchall():
        extra = defaults.get(row.code)
        if not extra:
            continue
        current = row.entitlements or {}
        if isinstance(current, str):
            try:
                current = json.loads(current)
            except ValueError:
                current = {}
        if not isinstance(current, dict):
            current = {}
        merged = {**current, **extra}
        bind.execute(plans.update().where(plans.c.id == row.id).values(entitlements=merged))


def upgrade():
    bind = op.get_bind()

    if "notifications" in _tables(bind):
        cols = _cols(bind, "notifications")
        missing = []
        if "read_at" not in cols:
            missing.append(sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
        if "action_url" not in cols:
            missing.append(sa.Column("action_url", sa.String(500), nullable=False, server_default=""))
        if "category" not in cols:
            missing.append(sa.Column("category", sa.String(40), nullable=False, server_default="general"))
        if "dedupe_key" not in cols:
            missing.append(sa.Column("dedupe_key", sa.String(200), nullable=True))
        if missing:
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table("notifications") as batch_op:
                    for column in missing:
                        batch_op.add_column(column)
            else:
                for column in missing:
                    op.add_column("notifications", column)
        _index(bind, "notifications", "ix_notifications_read_at", ["read_at"])
        _index(bind, "notifications", "ix_notifications_category", ["category"])
        _index(bind, "notifications", "ix_notifications_dedupe_key", ["dedupe_key"], unique=True)

    if "notification_preferences" not in _tables(bind):
        op.create_table(
            "notification_preferences",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("whatsapp_number", sa.String(32), nullable=False, server_default=""),
            sa.Column("whatsapp_opted_in_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("application_updates", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("interview_reminders", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("recruiter_messages", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "notification_preferences", "ix_notification_preferences_user_id",
           ["user_id"], unique=True)

    if "notification_deliveries" not in _tables(bind):
        op.create_table(
            "notification_deliveries",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("notification_id", sa.String(36),
                      sa.ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("channel", sa.String(20), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("provider_message_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("notification_id", "channel", name="uq_notification_delivery_channel"),
        )
    _index(bind, "notification_deliveries", "ix_notification_deliveries_notification_id",
           ["notification_id"])
    _index(bind, "notification_deliveries", "ix_notification_deliveries_channel", ["channel"])
    _index(bind, "notification_deliveries", "ix_notification_deliveries_status", ["status"])

    if "message_threads" not in _tables(bind):
        op.create_table(
            "message_threads",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("application_id", sa.String(36),
                      sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("internship_id", sa.String(36),
                      sa.ForeignKey("internships.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_id", sa.String(36),
                      sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recruiter_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("subject", sa.String(220), nullable=False, server_default=""),
            sa.Column("status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "message_threads", "ix_message_threads_application_id",
           ["application_id"], unique=True)
    _index(bind, "message_threads", "ix_message_threads_internship_id", ["internship_id"])
    _index(bind, "message_threads", "ix_message_threads_company_id", ["company_id"])
    _index(bind, "message_threads", "ix_message_threads_recruiter_user_id", ["recruiter_user_id"])
    _index(bind, "message_threads", "ix_message_threads_student_user_id", ["student_user_id"])
    _index(bind, "message_threads", "ix_message_threads_status", ["status"])
    _index(bind, "message_threads", "ix_message_threads_last_message_at", ["last_message_at"])

    if "messages" not in _tables(bind):
        op.create_table(
            "messages",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("thread_id", sa.String(36),
                      sa.ForeignKey("message_threads.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sender_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sender_role", sa.String(20), nullable=False),
            sa.Column("body", sa.Text(), nullable=False, server_default=""),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "messages", "ix_messages_thread_id", ["thread_id"])
    _index(bind, "messages", "ix_messages_sender_user_id", ["sender_user_id"])
    _index(bind, "messages", "ix_messages_read_at", ["read_at"])
    _index(bind, "messages", "ix_messages_created_at", ["created_at"])

    if "automation_runs" not in _tables(bind):
        op.create_table(
            "automation_runs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("run_type", sa.String(40), nullable=False, server_default="scheduled_sweep"),
            sa.Column("triggered_by_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("scanned", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("details", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "automation_runs", "ix_automation_runs_run_type", ["run_type"])
    _index(bind, "automation_runs", "ix_automation_runs_triggered_by_user_id",
           ["triggered_by_user_id"])
    _index(bind, "automation_runs", "ix_automation_runs_created_at", ["created_at"])

    _backfill_plan_entitlements(bind)


def downgrade():
    bind = op.get_bind()

    for table in ("automation_runs", "messages", "message_threads",
                  "notification_deliveries", "notification_preferences"):
        if table in _tables(bind):
            op.drop_table(table)

    if "notifications" in _tables(bind):
        cols = _cols(bind, "notifications")
        for index_name in ("ix_notifications_dedupe_key", "ix_notifications_category",
                           "ix_notifications_read_at"):
            if index_name in _indexes(bind, "notifications"):
                op.drop_index(index_name, table_name="notifications")
        removable = [name for name in ("read_at", "action_url", "category", "dedupe_key")
                     if name in cols]
        if removable:
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table("notifications") as batch_op:
                    for name in removable:
                        batch_op.drop_column(name)
            else:
                for name in removable:
                    op.drop_column("notifications", name)
