"""Add comprehensive student profile fields.

Revision ID: 0011_student_profile
Revises: 0010_communication_automation
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0011_student_profile"
down_revision = "0010_communication_automation"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "student_profiles" not in set(inspect(bind).get_table_names()):
        return
    existing = {c["name"] for c in inspect(bind).get_columns("student_profiles")}
    columns = [
        ("full_name", sa.String(160), ""), ("phone", sa.String(32), ""),
        ("alternate_email", sa.String(255), ""), ("date_of_birth", sa.String(10), ""),
        ("gender", sa.String(30), ""), ("address", sa.String(500), ""),
        ("district", sa.String(100), ""), ("division", sa.String(100), ""),
        ("postal_code", sa.String(20), ""), ("headline", sa.String(180), ""),
        ("bio", sa.Text(), ""), ("website", sa.String(700), ""),
        ("linkedin", sa.String(700), ""), ("github", sa.String(700), ""),
        ("portfolio", sa.String(700), ""), ("profile_photo_key", sa.String(700), ""),
        ("visibility", sa.String(20), "private"),
    ]
    missing = [sa.Column(name, kind, nullable=False, server_default=default)
               for name, kind, default in columns if name not in existing]
    for json_name in ("languages", "education", "experience", "projects"):
        if json_name not in existing:
            missing.append(sa.Column(json_name, sa.JSON(), nullable=False, server_default="[]"))
    if missing:
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("student_profiles") as batch_op:
                for column in missing:
                    batch_op.add_column(column)
        else:
            for column in missing:
                op.add_column("student_profiles", column)


def downgrade():
    bind = op.get_bind()
    if "student_profiles" not in set(inspect(bind).get_table_names()):
        return
    names = ["full_name", "phone", "alternate_email", "date_of_birth", "gender",
             "address", "district", "division", "postal_code", "headline", "bio",
             "website", "linkedin", "github", "portfolio", "languages", "education",
             "experience", "projects", "profile_photo_key", "visibility"]
    existing = {c["name"] for c in inspect(bind).get_columns("student_profiles")}
    with op.batch_alter_table("student_profiles") as batch_op:
        for name in names:
            if name in existing:
                batch_op.drop_column(name)
