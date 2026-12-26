"""Phase 10: assessment and interview platform.

Adds recruiter-created assessments/questions/attempts and AI mock interview
sessions. New tables only; existing Phase 3 mock_interviews and Phase 8
interview_schedules tables are unchanged.

Revision ID: 0008_assessment_interview_platform
Revises: 0007_career_development
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0008_assessment_interview_platform"
down_revision = "0007_career_development"
branch_labels = None
depends_on = None


def _tables(bind):
    return set(inspect(bind).get_table_names())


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

    if "assessments" not in tables:
        op.create_table(
            "assessments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_by_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_id", sa.String(36),
                      sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True),
            sa.Column("internship_id", sa.String(36),
                      sa.ForeignKey("internships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(220), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("assessment_type", sa.String(20), nullable=False, server_default="mixed"),
            sa.Column("difficulty", sa.String(20), nullable=False, server_default="intermediate"),
            sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("pass_score", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("skills", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "assessments", "ix_assessments_created_by_user_id", ["created_by_user_id"])
    _index(bind, "assessments", "ix_assessments_company_id", ["company_id"])
    _index(bind, "assessments", "ix_assessments_internship_id", ["internship_id"])
    _index(bind, "assessments", "ix_assessments_status", ["status"])

    if "assessment_questions" not in tables:
        op.create_table(
            "assessment_questions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("assessment_id", sa.String(36),
                      sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
            sa.Column("order_index", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("question_type", sa.String(20), nullable=False, server_default="mcq"),
            sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
            sa.Column("points", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("options", sa.JSON(), nullable=False),
            sa.Column("correct_option", sa.Integer(), nullable=True),
            sa.Column("expected_keywords", sa.JSON(), nullable=False),
            sa.Column("model_answer", sa.Text(), nullable=False, server_default=""),
            sa.Column("starter_code", sa.Text(), nullable=False, server_default=""),
            sa.Column("language", sa.String(20), nullable=False, server_default="python"),
            sa.Column("function_name", sa.String(80), nullable=False, server_default=""),
            sa.Column("test_cases", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "assessment_questions", "ix_assessment_questions_assessment_id", ["assessment_id"])

    if "assessment_attempts" not in tables:
        op.create_table(
            "assessment_attempts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("assessment_id", sa.String(36),
                      sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("application_id", sa.String(36),
                      sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
            sa.Column("answers", sa.JSON(), nullable=False),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("max_score", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("passed", sa.Boolean(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "assessment_attempts", "ix_assessment_attempts_assessment_id", ["assessment_id"])
    _index(bind, "assessment_attempts", "ix_assessment_attempts_user_id", ["user_id"])
    _index(bind, "assessment_attempts", "ix_assessment_attempts_application_id", ["application_id"])
    _index(bind, "assessment_attempts", "ix_assessment_attempts_status", ["status"])

    if "interview_sessions" not in tables:
        op.create_table(
            "interview_sessions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("internship_id", sa.String(36),
                      sa.ForeignKey("internships.id", ondelete="SET NULL"), nullable=True),
            sa.Column("role_title", sa.String(180), nullable=False),
            sa.Column("interview_type", sa.String(30), nullable=False, server_default="HR"),
            sa.Column("difficulty", sa.String(20), nullable=False, server_default="intermediate"),
            sa.Column("mode", sa.String(10), nullable=False, server_default="text"),
            sa.Column("questions", sa.JSON(), nullable=False),
            sa.Column("answers", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("report", sa.JSON(), nullable=False),
            sa.Column("source", sa.String(40), nullable=False, server_default="deterministic_rubric"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "interview_sessions", "ix_interview_sessions_user_id", ["user_id"])
    _index(bind, "interview_sessions", "ix_interview_sessions_status", ["status"])


def downgrade():
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("interview_sessions", "assessment_attempts", "assessment_questions", "assessments"):
        if table in tables:
            op.drop_table(table)
