"""Database access.

The API signs in as APP_ROLE, which owns no tables and cannot bypass row security.
Without a family set on the transaction, every family table looks empty.
"""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import URL, Row, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from .config import Settings

APP_ROLE = "pinchlore_app"
RELAY_ROLE = "pinchlore_relay"  # can only read the outbox, which holds IDs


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
        self.engine: AsyncEngine = create_async_engine(app_url(s), pool_pre_ping=True, hide_parameters=True)

    @asynccontextmanager
    async def family(self, family_id: UUID) -> AsyncIterator[AsyncConnection]:
        """A transaction that can only see and change one family."""
        async with self.engine.begin() as conn:
            await use_family(conn, family_id)
            yield conn

    @asynccontextmanager
    async def anyone(self, family_id: UUID | None) -> AsyncIterator[AsyncConnection]:
        """For public recipes: a visitor who isn't signed in sees only what was shared."""
        async with self.engine.begin() as conn:
            if family_id:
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


async def one(conn: AsyncConnection, sql: str, **params: Any) -> Row[Any] | None:
    return (await conn.execute(text(sql), params)).one_or_none()


async def the(conn: AsyncConnection, sql: str, **params: Any) -> Row[Any]:
    """For a row that must exist."""
    return (await conn.execute(text(sql), params)).one()


async def rows(conn: AsyncConnection, sql: str, **params: Any) -> Sequence[Row[Any]]:
    return (await conn.execute(text(sql), params)).all()


async def run(conn: AsyncConnection, sql: str, **params: Any) -> int:
    """Returns how many rows changed."""
    return (await conn.execute(text(sql), params)).rowcount
