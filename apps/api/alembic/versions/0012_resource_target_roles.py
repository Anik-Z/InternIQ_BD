"""Add target roles to learning resources.

Revision ID: 0012_resource_target_roles
Revises: 0011_student_profile
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0012_resource_target_roles"
down_revision = "0011_student_profile"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "resources" not in set(inspect(bind).get_table_names()):
        return
    columns = {column["name"] for column in inspect(bind).get_columns("resources")}
    if "target_roles" not in columns:
        op.add_column(
            "resources",
            sa.Column("target_roles", sa.JSON(), nullable=False, server_default="[]"),
        )


def downgrade():
    bind = op.get_bind()
    if "resources" not in set(inspect(bind).get_table_names()):
        return
    columns = {column["name"] for column in inspect(bind).get_columns("resources")}
    if "target_roles" in columns:
        op.drop_column("resources", "target_roles")
