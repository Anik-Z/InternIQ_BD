"""Add content lifecycle, moderation and expiry fields.

Revision ID: 0002_content_moderation
Revises: 0001_initial_schema
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_content_moderation"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def _columns(table):
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def upgrade():
    # The original baseline uses metadata.create_all; guard against columns already
    # present when a fresh database is initialized from the current model metadata.
    if "is_active" not in _columns("companies"):
        op.add_column("companies", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    cols = _columns("internships")
    if "moderation_reason" not in cols:
        op.add_column("internships", sa.Column("moderation_reason", sa.Text(), nullable=False, server_default=""))
    if "reviewed_by_user_id" not in cols:
        op.add_column("internships", sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True))
        if op.get_bind().dialect.name != "sqlite":
            op.create_foreign_key("fk_internships_reviewed_by_user_id_users", "internships", "users", ["reviewed_by_user_id"], ["id"], ondelete="SET NULL")
    if "reviewed_at" not in cols:
        op.add_column("internships", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    if "expires_at" not in cols:
        op.add_column("internships", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_internships_expires_at", "internships", ["expires_at"])


def downgrade():
    cols = _columns("internships")
    if "expires_at" in cols:
        try:
            op.drop_index("ix_internships_expires_at", table_name="internships")
        except Exception:
            pass
    if op.get_bind().dialect.name == "sqlite":
        # SQLite requires table recreation to remove a column participating in an FK.
        naming = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
        with op.batch_alter_table("internships", recreate="always", naming_convention=naming) as batch:
            if "reviewed_by_user_id" in cols:
                try:
                    batch.drop_constraint("fk_internships_reviewed_by_user_id_users", type_="foreignkey")
                except Exception:
                    pass
                batch.drop_column("reviewed_by_user_id")
            for column in ("expires_at", "reviewed_at", "moderation_reason"):
                if column in cols:
                    batch.drop_column(column)
        if "is_active" in _columns("companies"):
            with op.batch_alter_table("companies", recreate="always") as batch:
                batch.drop_column("is_active")
    else:
        if "reviewed_by_user_id" in cols:
            op.drop_constraint("fk_internships_reviewed_by_user_id_users", "internships", type_="foreignkey")
            op.drop_column("internships", "reviewed_by_user_id")
        for column in ("expires_at", "reviewed_at", "moderation_reason"):
            if column in cols:
                op.drop_column("internships", column)
        if "is_active" in _columns("companies"):
            op.drop_column("companies", "is_active")
