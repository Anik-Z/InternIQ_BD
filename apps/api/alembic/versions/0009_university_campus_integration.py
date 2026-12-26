"""Phase 11: university and campus integration.

Adds university accounts, student affiliation verification, career services,
campus recruitment programs with registrations, and university scope /
visibility columns on internships. Guarded with SQLAlchemy inspection so it
also runs against databases where the base tables predate this revision.

Revision ID: 0009_university_campus_integration
Revises: 0008_assessment_interview_platform
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0009_university_campus_integration"
down_revision = "0008_assessment_interview_platform"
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

    if "universities" not in tables:
        op.create_table(
            "universities",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(180), nullable=False, unique=True),
            sa.Column("location", sa.String(180), nullable=False,
                      server_default="Dhaka, Bangladesh"),
            sa.Column("website", sa.String(500), nullable=False, server_default=""),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("logo_text", sa.String(8), nullable=False, server_default="UN"),
            sa.Column("owner_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        tables.add("universities")
    _index(bind, "universities", "ix_universities_name", ["name"])
    _index(bind, "universities", "ix_universities_owner_user_id", ["owner_user_id"])

    if "university_student_verifications" not in tables:
        op.create_table(
            "university_student_verifications",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("university_id", sa.String(36),
                      sa.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_identifier", sa.String(80), nullable=False),
            sa.Column("department", sa.String(100), nullable=False, server_default=""),
            sa.Column("graduation_year", sa.Integer(), nullable=True),
            sa.Column("note", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("review_reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("reviewed_by_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("university_id", "student_user_id",
                                name="uq_university_student_verification"),
        )
    _index(bind, "university_student_verifications",
           "ix_university_student_verifications_university_id", ["university_id"])
    _index(bind, "university_student_verifications",
           "ix_university_student_verifications_student_user_id", ["student_user_id"])
    _index(bind, "university_student_verifications",
           "ix_university_student_verifications_status", ["status"])

    if "university_career_services" not in tables:
        op.create_table(
            "university_career_services",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("university_id", sa.String(36),
                      sa.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_by_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(220), nullable=False),
            sa.Column("service_type", sa.String(30), nullable=False, server_default="resource"),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("url", sa.String(700), nullable=False, server_default=""),
            sa.Column("location", sa.String(180), nullable=False, server_default=""),
            sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "university_career_services",
           "ix_university_career_services_university_id", ["university_id"])
    _index(bind, "university_career_services",
           "ix_university_career_services_is_published", ["is_published"])

    if "campus_programs" not in tables:
        op.create_table(
            "campus_programs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("university_id", sa.String(36),
                      sa.ForeignKey("universities.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_by_user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("company_id", sa.String(36),
                      sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(220), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("program_type", sa.String(30), nullable=False, server_default="other"),
            sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("location", sa.String(180), nullable=False, server_default=""),
            sa.Column("mode", sa.String(40), nullable=False, server_default="On-campus"),
            sa.Column("capacity", sa.Integer(), nullable=True),
            sa.Column("skills", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _index(bind, "campus_programs", "ix_campus_programs_university_id", ["university_id"])
    _index(bind, "campus_programs", "ix_campus_programs_company_id", ["company_id"])
    _index(bind, "campus_programs", "ix_campus_programs_status", ["status"])

    if "campus_program_registrations" not in tables:
        op.create_table(
            "campus_program_registrations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("program_id", sa.String(36),
                      sa.ForeignKey("campus_programs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="registered"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("program_id", "user_id", name="uq_campus_program_registration"),
        )
    _index(bind, "campus_program_registrations",
           "ix_campus_program_registrations_program_id", ["program_id"])
    _index(bind, "campus_program_registrations",
           "ix_campus_program_registrations_user_id", ["user_id"])
    _index(bind, "campus_program_registrations",
           "ix_campus_program_registrations_status", ["status"])

    if "internships" in _tables(bind):
        cols = _cols(bind, "internships")
        missing = []
        if "university_id" not in cols:
            missing.append(sa.Column(
                "university_id", sa.String(36),
                sa.ForeignKey("universities.id", ondelete="SET NULL",
                              name="fk_internships_university_id"), nullable=True))
        if "visibility" not in cols:
            missing.append(sa.Column(
                "visibility", sa.String(20), nullable=False, server_default="public"))
        if missing:
            if bind.dialect.name == "sqlite":
                # SQLite rejects ALTER TABLE ADD COLUMN with a table-level FK
                # constraint definition; batch mode rebuilds the table instead.
                with op.batch_alter_table("internships") as batch_op:
                    for column in missing:
                        batch_op.add_column(column)
            else:
                for column in missing:
                    op.add_column("internships", column)
        _index(bind, "internships", "ix_internships_university_id", ["university_id"])


def downgrade():
    bind = op.get_bind()
    tables = _tables(bind)

    if "internships" in tables:
        cols = _cols(bind, "internships")
        if "ix_internships_university_id" in _indexes(bind, "internships"):
            op.drop_index("ix_internships_university_id", table_name="internships")
        if "visibility" in cols or "university_id" in cols:
            if bind.dialect.name == "sqlite":
                # SQLite cannot drop a column that is referenced by a table-level
                # FK definition; rebuild the table through batch mode instead.
                with op.batch_alter_table("internships") as batch_op:
                    if "visibility" in cols:
                        batch_op.drop_column("visibility")
                    if "university_id" in cols:
                        batch_op.drop_column("university_id")
            else:
                if "visibility" in cols:
                    op.drop_column("internships", "visibility")
                if "university_id" in cols:
                    op.drop_column("internships", "university_id")

    for table in ("campus_program_registrations", "campus_programs",
                  "university_career_services", "university_student_verifications",
                  "universities"):
        if table in _tables(bind):
            op.drop_table(table)
