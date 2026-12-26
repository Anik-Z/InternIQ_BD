"""Recruiter ownership and company verification."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
revision = "0005_recruiter_portal"
down_revision = "0004_ai_preparation"
branch_labels = None
depends_on = None

def upgrade():
    bind=op.get_bind(); cols={c["name"] for c in inspect(bind).get_columns("companies")}
    with op.batch_alter_table("companies") as batch:
        if "owner_user_id" not in cols:
            batch.add_column(sa.Column("owner_user_id", sa.String(36), nullable=True))
            batch.create_foreign_key("fk_companies_owner_user_id_users", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
        if "is_verified" not in cols:
            batch.add_column(sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    indexes={i["name"] for i in inspect(bind).get_indexes("companies")}
    if "ix_companies_owner_user_id" not in indexes:
        op.create_index("ix_companies_owner_user_id", "companies", ["owner_user_id"])

def downgrade():
    with op.batch_alter_table("companies") as batch:
        batch.drop_index("ix_companies_owner_user_id")
        batch.drop_column("is_verified")
        batch.drop_column("owner_user_id")
