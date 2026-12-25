"""Run once per release, as the database owner: python -m app.migrate"""

from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql

from .config import Settings, settings
from .db import APP_ROLE


def migrate(s: Settings) -> None:
    owner = {
        "host": s.db_host, "port": s.db_port, "dbname": s.db_name,
        "user": s.db_owner, "password": s.db_owner_password.get_secret_value(),
    }
    password = s.db_app_password.get_secret_value()
    if not password:
        raise SystemExit("db_app_password is empty. Run: npm run setup")
    with psycopg.connect(**owner, autocommit=True) as conn:  # type: ignore[arg-type]
        role = sql.Identifier(APP_ROLE)
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [APP_ROLE]).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {}").format(role))
        conn.execute(
            sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                role, sql.Literal(password)
            )
        )
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    config.attributes["settings"] = s
    command.upgrade(config, "head")


if __name__ == "__main__":
    migrate(settings())
    print("Database is up to date.")
