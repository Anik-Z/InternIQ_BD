from logging.config import fileConfig
import os
from alembic import context
from sqlalchemy import engine_from_config, inspect, pool, text
from app.database import Base
from app import models  # noqa: F401 - register all model metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
config.set_main_option("sqlalchemy.url", os.getenv("DATABASE_URL", "sqlite:///./interniq.db").replace("%", "%%"))
target_metadata = Base.metadata

VERSION_NUM_LENGTH = 128


def _prepare_version_table(connection):
    """Widen Alembic's version column on PostgreSQL for long revision IDs.

    Alembic creates `alembic_version.version_num` as VARCHAR(32), but revision
    IDs such as `0008_assessment_interview_platform` and
    `0009_university_campus_integration` are longer. Pre-creating/widening the
    table keeps existing revision IDs valid on PostgreSQL while no-op on SQLite.
    """
    if connection.dialect.name != "postgresql":
        return
    # Always commit/close the inspection transaction before returning so Alembic's
    # own migration transaction is a real root transaction that commits (a pending
    # implicit transaction here would cause the whole migration to roll back on
    # connection close).
    with connection.begin():
        inspector = inspect(connection)
        if "alembic_version" not in inspector.get_table_names():
            connection.execute(text(
                f"CREATE TABLE alembic_version ("
                f"version_num VARCHAR({VERSION_NUM_LENGTH}) NOT NULL PRIMARY KEY)"))
            return
        column = next(
            (col for col in inspector.get_columns("alembic_version")
             if col["name"] == "version_num"), None)
        length = getattr(column["type"], "length", None) if column else None
        if length is not None and length < VERSION_NUM_LENGTH:
            connection.execute(text(
                f"ALTER TABLE alembic_version ALTER COLUMN version_num "
                f"TYPE VARCHAR({VERSION_NUM_LENGTH})"))


def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle":"named"}, compare_type=True)
    with context.begin_transaction(): context.run_migrations()

def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        _prepare_version_table(connection)
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction(): context.run_migrations()

if context.is_offline_mode(): run_migrations_offline()
else: run_migrations_online()
