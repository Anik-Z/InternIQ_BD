"""Phase 9: AI career development (roadmaps, study plans, assessments, progress)
and learning-resource metadata on the existing resources table.

Revision ID: 0007_career_development
Revises: 0006_application_intelligence
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0007_career_development"
down_revision = "0006_application_intelligence"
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


def _index(bind, table, name, columns):
    if name not in _indexes(bind, table):
        op.create_index(name, table, columns)


def upgrade():
    bind = op.get_bind()
    tables = _tables(bind)

    # The resources table predates Phase 9; add columns that older databases
    # may be missing without touching existing rows.
    if "resources" in tables:
        cols = _cols(bind, "resources")
        if "skills" not in cols:
            op.add_column("resources", sa.Column("skills", sa.JSON(), nullable=True))
        if "is_approved" not in cols:
            op.add_column("resources", sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "reviewed_by_user_id" not in cols:
            op.add_column("resources", sa.Column("reviewed_by_user_id", sa.String(36), nullable=True))
        if "reviewed_at" not in cols:
            op.add_column("resources", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))

    if "career_roadmaps" not in tables:
        op.create_table(
            "career_roadmaps",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("target_role", sa.String(180), nullable=False),
            sa.Column("internship_id", sa.String(36), sa.ForeignKey("internships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("horizon_weeks", sa.Integer(), nullable=False, server_default="8"),
            sa.Column("current_skills", sa.JSON(), nullable=False),
            sa.Column("required_skills", sa.JSON(), nullable=False),
            sa.Column("matched_skills", sa.JSON(), nullable=False),
            sa.Column("missing_skills", sa.JSON(), nullable=False),
            sa.Column("readiness_percent", sa.Integer(), nullable=True),
            sa.Column("milestones", sa.JSON(), nullable=False),
            sa.Column("recommended_resource_ids", sa.JSON(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False, server_default=""),
            sa.Column("source", sa.String(40), nullable=False, server_default="deterministic_fallback"),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "career_roadmaps", "ix_career_roadmaps_user_id", ["user_id"])
    _index(bind, "career_roadmaps", "ix_career_roadmaps_status", ["status"])

    if "study_plans" not in tables:
        op.create_table(
            "study_plans",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("roadmap_id", sa.String(36), sa.ForeignKey("career_roadmaps.id", ondelete="SET NULL"), nullable=True),
            sa.Column("target_role", sa.String(180), nullable=False),
            sa.Column("title", sa.String(220), nullable=False),
            sa.Column("duration_days", sa.Integer(), nullable=False, server_default="14"),
            sa.Column("daily_minutes", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("focus_skills", sa.JSON(), nullable=False),
            sa.Column("tasks", sa.JSON(), nullable=False),
            sa.Column("coaching_tip", sa.Text(), nullable=False, server_default=""),
            sa.Column("source", sa.String(40), nullable=False, server_default="deterministic_fallback"),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "study_plans", "ix_study_plans_user_id", ["user_id"])
    _index(bind, "study_plans", "ix_study_plans_roadmap_id", ["roadmap_id"])
    _index(bind, "study_plans", "ix_study_plans_status", ["status"])

    if "skill_assessments" not in tables:
        op.create_table(
            "skill_assessments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("target_role", sa.String(180), nullable=False),
            sa.Column("skill", sa.String(120), nullable=False),
            sa.Column("difficulty", sa.String(20), nullable=False, server_default="intermediate"),
            sa.Column("questions", sa.JSON(), nullable=False),
            sa.Column("answers", sa.JSON(), nullable=False),
            sa.Column("max_score", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("level", sa.String(30), nullable=False, server_default=""),
            sa.Column("feedback", sa.JSON(), nullable=False),
            sa.Column("source", sa.String(40), nullable=False, server_default="deterministic_rubric"),
            sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
    _index(bind, "skill_assessments", "ix_skill_assessments_user_id", ["user_id"])
    _index(bind, "skill_assessments", "ix_skill_assessments_status", ["status"])

    if "skill_progress" not in tables:
        op.create_table(
            "skill_progress",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("skill", sa.String(120), nullable=False),
            sa.Column("skill_key", sa.String(120), nullable=False),
            sa.Column("target_role", sa.String(180), nullable=False, server_default=""),
            sa.Column("target_role_key", sa.String(180), nullable=False, server_default=""),
            sa.Column("status", sa.String(20), nullable=False, server_default="not_started"),
            sa.Column("mastery", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("evidence", sa.String(240), nullable=False, server_default=""),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "skill_key", "target_role_key", name="uq_skill_progress_user_skill_role"),
        )
    _index(bind, "skill_progress", "ix_skill_progress_user_id", ["user_id"])
    _index(bind, "skill_progress", "ix_skill_progress_skill_key", ["skill_key"])


def downgrade():
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("skill_progress", "skill_assessments", "study_plans", "career_roadmaps"):
        if table in tables:
            op.drop_table(table)
    # Additive resources metadata columns are intentionally left in place to
    # avoid dropping data if this migration is re-applied.
