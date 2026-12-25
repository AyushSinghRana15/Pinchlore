"""Run once per release, as the database owner: python -m app.migrate"""

from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql

from .config import Settings, settings
from .db import APP_ROLE, RELAY_ROLE


def prepare_temporal(conn: psycopg.Connection, password: str) -> None:
    """Temporal keeps its own two databases here, with a login that can't reach the families' one."""
    role = sql.Identifier("temporal")
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'temporal'").fetchone():
        conn.execute(sql.SQL("CREATE ROLE {}").format(role))
    conn.execute(sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(role, sql.Literal(password)))
    for name in ("temporal", "temporal_visibility"):
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(name), role))


def migrate(s: Settings) -> None:
    owner = {
        "host": s.db_host, "port": s.db_port, "dbname": s.db_name,
        "user": s.db_owner, "password": s.db_owner_password.get_secret_value(),
    }
    roles = {APP_ROLE: s.db_app_password.get_secret_value(), RELAY_ROLE: s.db_relay_password.get_secret_value()}
    if not all(roles.values()):
        raise SystemExit("A database password is empty. Run: npm run setup")
    with psycopg.connect(**owner, autocommit=True) as conn:  # type: ignore[arg-type]
        for name, password in roles.items():
            role = sql.Identifier(name)
            if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [name]).fetchone():
                conn.execute(sql.SQL("CREATE ROLE {}").format(role))
            conn.execute(
                sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                    role, sql.Literal(password)
                )
            )
        # No other login on this server may even connect to the families' database.
        database = sql.Identifier(s.db_name)
        conn.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(database))
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(database, *map(sql.Identifier, roles)))
        if temporal := s.db_temporal_password.get_secret_value():
            prepare_temporal(conn, temporal)
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    config.attributes["settings"] = s
    command.upgrade(config, "head")


if __name__ == "__main__":
    migrate(settings())
    print("Database is up to date.")
