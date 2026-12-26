"""AI knowledge base and usage telemetry.

Revision ID: 0004_ai_preparation
Revises: 0003_feed_intelligence
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_ai_preparation"
down_revision = "0003_feed_intelligence"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "ai_knowledge_documents" not in tables:
        op.create_table(
            "ai_knowledge_documents",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("title", sa.String(220), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("source_url", sa.String(700), nullable=False, server_default=""),
            sa.Column("category", sa.String(80), nullable=False, server_default="career"),
            sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "ai_usage_logs" not in tables:
        op.create_table(
            "ai_usage_logs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("feature", sa.String(60), nullable=False),
            sa.Column("provider", sa.String(60), nullable=False, server_default="fallback"),
            sa.Column("input_chars", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("output_chars", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    for table, index, column in [
        ("ai_knowledge_documents", "ix_ai_knowledge_documents_title", "title"),
        ("ai_knowledge_documents", "ix_ai_knowledge_documents_is_approved", "is_approved"),
        ("ai_usage_logs", "ix_ai_usage_logs_user_id", "user_id"),
        ("ai_usage_logs", "ix_ai_usage_logs_feature", "feature"),
        ("ai_usage_logs", "ix_ai_usage_logs_created_at", "created_at"),
    ]:
        existing = {item["name"] for item in inspect(bind).get_indexes(table)}
        if index not in existing:
            op.create_index(index, table, [column])

def downgrade():
    op.drop_table("ai_usage_logs")
    op.drop_table("ai_knowledge_documents")
