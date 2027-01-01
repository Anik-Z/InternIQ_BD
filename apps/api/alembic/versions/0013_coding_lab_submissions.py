"""Coding practice lab submissions.

Adds the ``coding_lab_submissions`` table for server-persisted practice
submissions (Python, Java and C++). Revision is guarded with table/index inspection so it can be
re-applied safely against partially migrated databases.

Revision ID: 0013_coding_lab_submissions
Revises: 0012_resource_target_roles
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0013_coding_lab_submissions"
down_revision = "0012_resource_target_roles"
branch_labels = None
depends_on = None


def _tables(bind):
    return set(inspect(bind).get_table_names())


def _indexes(bind, table):
    if table not in _tables(bind):
        return set()
    return {item["name"] for item in inspect(bind).get_indexes(table)}


def _index(bind, table, name, columns):
    if name not in _indexes(bind, table):
        op.create_index(name, table, columns)


def upgrade():
    bind = op.get_bind()
    if "coding_lab_submissions" not in _tables(bind):
        op.create_table(
            "coding_lab_submissions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("problem_id", sa.String(120), nullable=False),
            sa.Column("language", sa.String(20), nullable=False, server_default="python"),
            sa.Column("code", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(30), nullable=False, server_default="wrong_answer"),
            sa.Column("passed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("runtime_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_category", sa.String(80), nullable=False, server_default=""),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "coding_lab_submissions", "ix_coding_lab_submissions_user_id", ["user_id"])
    _index(bind, "coding_lab_submissions", "ix_coding_lab_submissions_problem_id", ["problem_id"])
    _index(bind, "coding_lab_submissions", "ix_coding_lab_submissions_status", ["status"])
    _index(bind, "coding_lab_submissions", "ix_coding_lab_submissions_created_at", ["created_at"])
    _index(bind, "coding_lab_submissions",
           "ix_coding_lab_submissions_user_problem_created",
           ["user_id", "problem_id", "created_at"])
    _index(bind, "coding_lab_submissions", "ix_coding_lab_submissions_user_status",
           ["user_id", "status"])


def downgrade():
    bind = op.get_bind()
    if "coding_lab_submissions" in _tables(bind):
        op.drop_table("coding_lab_submissions")
