"""Add feed health, scheduling and canonical duplicate fingerprints.

Revision ID: 0003_feed_intelligence
Revises: 0002_content_moderation
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_feed_intelligence"
down_revision = "0002_content_moderation"
branch_labels = None
depends_on = None


def _cols(table):
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}


def upgrade():
    source_cols = _cols("internship_sources")
    additions = [
        ("consecutive_failures", sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0")),
        ("last_success_at", sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True)),
        ("next_sync_at", sa.Column("next_sync_at", sa.DateTime(timezone=True), nullable=True)),
        ("last_http_status", sa.Column("last_http_status", sa.Integer(), nullable=True)),
        ("last_item_count", sa.Column("last_item_count", sa.Integer(), nullable=False, server_default="0")),
        ("total_imported", sa.Column("total_imported", sa.Integer(), nullable=False, server_default="0")),
    ]
    for name, column in additions:
        if name not in source_cols:
            op.add_column("internship_sources", column)
    if "next_sync_at" not in source_cols:
        op.create_index("ix_internship_sources_next_sync_at", "internship_sources", ["next_sync_at"])
    job_cols = _cols("internships")
    if "source_fingerprint" not in job_cols:
        op.add_column("internships", sa.Column("source_fingerprint", sa.String(length=64), nullable=True))
        op.create_index("ix_internships_source_fingerprint", "internships", ["source_fingerprint"], unique=True)


def downgrade():
    job_cols = _cols("internships")
    if "source_fingerprint" in job_cols:
        op.drop_index("ix_internships_source_fingerprint", table_name="internships")
        op.drop_column("internships", "source_fingerprint")
    source_cols = _cols("internship_sources")
    if "next_sync_at" in source_cols:
        op.drop_index("ix_internship_sources_next_sync_at", table_name="internship_sources")
    for name in ("total_imported", "last_item_count", "last_http_status", "next_sync_at", "last_success_at", "consecutive_failures"):
        if name in _cols("internship_sources"):
            op.drop_column("internship_sources", name)
