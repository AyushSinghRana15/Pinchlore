"""Database access.

The API signs in as APP_ROLE, which owns no tables and cannot bypass row security.
Without a family set on the transaction, every family table looks empty.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from .config import Settings

APP_ROLE = "pinchlore_app"


def app_url(s: Settings) -> URL:
    return URL.create(
        "postgresql+psycopg", APP_ROLE, s.db_app_password.get_secret_value(), s.db_host, s.db_port, s.db_name
    )


def owner_url(s: Settings) -> URL:
    return URL.create(
        "postgresql+psycopg", s.db_owner, s.db_owner_password.get_secret_value(), s.db_host, s.db_port, s.db_name
    )


class Database:
    def __init__(self, s: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine(app_url(s), pool_pre_ping=True)

    @asynccontextmanager
    async def family(self, family_id: UUID) -> AsyncIterator[AsyncConnection]:
        """A transaction that can only see and change one family."""
        async with self.engine.begin() as conn:
            await use_family(conn, family_id)
            yield conn

    @asynccontextmanager
    async def token(self, token_hash: str) -> AsyncIterator[AsyncConnection]:
        """A transaction that can only see the one invite or session matching this token."""
        async with self.engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.token_hash', :h, true)"), {"h": token_hash})
            yield conn


async def use_family(conn: AsyncConnection, family_id: UUID) -> None:
    # "true" limits the setting to this transaction, so pooled connections never carry it over.
    await conn.execute(text("SELECT set_config('app.family_id', :f, true)"), {"f": str(family_id)})
