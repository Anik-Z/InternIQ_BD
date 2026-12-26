"""Phase 8: application intelligence (matching, interviews, notifications)
plus the identity/CV tables added to models for the deferred Phase 8 items.

Revision ID: 0006_application_intelligence
Revises: 0005_recruiter_portal
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0006_application_intelligence"
down_revision = "0005_recruiter_portal"
branch_labels = None
depends_on = None


def _tables(bind):
    return set(inspect(bind).get_table_names())


def _cols(bind, table):
    if table not in _tables(bind):
        return set()
    return {c["name"] for c in inspect(bind).get_columns(table)}


def upgrade():
    bind = op.get_bind()
    tables = _tables(bind)

    # --- Phase 8 application intelligence -----------------------------------
    if "interview_schedules" not in tables:
        op.create_table(
            "interview_schedules",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("internship_id", sa.String(36), sa.ForeignKey("internships.id", ondelete="CASCADE"), nullable=False),
            sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_id", sa.String(36), sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(220), nullable=False, server_default="Interview"),
            sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("mode", sa.String(30), nullable=False, server_default="Online"),
            sa.Column("location", sa.String(500), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(30), nullable=False, server_default="scheduled"),
            sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "notifications" not in tables:
        op.create_table(
            "notifications",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
            sa.Column("interview_schedule_id", sa.String(36), sa.ForeignKey("interview_schedules.id", ondelete="SET NULL"), nullable=True),
            sa.Column("type", sa.String(60), nullable=False),
            sa.Column("subject", sa.String(220), nullable=False),
            sa.Column("body", sa.Text(), nullable=False, server_default=""),
            sa.Column("channel", sa.String(20), nullable=False, server_default="email"),
            sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    app_cols = _cols(bind, "applications")
    additions = [
        ("match_score", sa.Column("match_score", sa.Integer(), nullable=True)),
        ("matched_skills", sa.Column("matched_skills", sa.JSON(), nullable=True)),
        ("missing_skills", sa.Column("missing_skills", sa.JSON(), nullable=True)),
        ("match_computed_at", sa.Column("match_computed_at", sa.DateTime(timezone=True), nullable=True)),
        ("cv_upload_id", sa.Column("cv_upload_id", sa.String(36), nullable=True)),
        ("is_shortlisted", sa.Column("is_shortlisted", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("shortlisted_at", sa.Column("shortlisted_at", sa.DateTime(timezone=True), nullable=True)),
        ("status_changed_at", sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for name, column in additions:
        if name not in app_cols:
            op.add_column("applications", column)
    idx = {i["name"] for i in inspect(bind).get_indexes("applications")} if "applications" in tables else set()
    if "ix_applications_match_score" not in idx:
        op.create_index("ix_applications_match_score", "applications", ["match_score"])
    if "ix_applications_is_shortlisted" not in idx:
        op.create_index("ix_applications_is_shortlisted", "applications", ["is_shortlisted"])

    # Columns present in models.py since the identity/payments work began.
    user_cols = _cols(bind, "users")
    if "is_verified" not in user_cols:
        op.add_column("users", sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    sub_cols = _cols(bind, "user_subscriptions")
    for name, column in [
        ("payment_provider", sa.Column("payment_provider", sa.String(40), nullable=False, server_default="manual")),
        ("external_reference", sa.Column("external_reference", sa.String(180), nullable=False, server_default="")),
        ("invoice_url", sa.Column("invoice_url", sa.String(700), nullable=False, server_default="")),
        ("canceled_at", sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True)),
        ("current_period_start", sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True)),
        ("current_period_end", sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True)),
    ]:
        if name not in sub_cols:
            op.add_column("user_subscriptions", column)

    cv_cols = _cols(bind, "cv_uploads")
    if "cv_uploads" in tables and "extracted_skills" not in cv_cols:
        op.add_column("cv_uploads", sa.Column("extracted_skills", sa.JSON(), nullable=True))

    # --- Identity/CV tables present in models.py (created by 0001 on fresh DBs,
    # created here for databases that predate them) --------------------------
    from app.database import Base
    from app import models  # noqa: F401
    for name in ("refresh_tokens", "email_verifications", "password_resets",
                 "mfa_secrets", "cv_uploads", "resources",
                 "payment_transactions", "invoices"):
        if name not in _tables(bind):
            Base.metadata.tables[name].create(bind)


def downgrade():
    bind = op.get_bind()
    tables = _tables(bind)
    app_cols = _cols(bind, "applications")
    if "applications" in tables:
        existing_indexes = {i["name"] for i in inspect(bind).get_indexes("applications")}
        for idx in ("ix_applications_match_score", "ix_applications_is_shortlisted"):
            if idx in existing_indexes:
                op.drop_index(idx, table_name="applications")
        droppable = [name for name in ("status_changed_at", "shortlisted_at", "is_shortlisted", "cv_upload_id",
                                       "match_computed_at", "missing_skills", "matched_skills", "match_score")
                     if name in app_cols]
        if droppable:
            with op.batch_alter_table("applications") as batch:
                for name in droppable:
                    batch.drop_column(name)
    if "notifications" in _tables(bind):
        op.drop_table("notifications")
    if "interview_schedules" in _tables(bind):
        op.drop_table("interview_schedules")
