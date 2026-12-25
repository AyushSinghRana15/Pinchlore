"""Tells open screens to refresh. Postgres carries only a member ID, never any content."""

import asyncio
import contextlib
import logging
from collections import defaultdict
from uuid import UUID

import psycopg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .config import Settings
from .db import APP_ROLE

log = logging.getLogger(__name__)
CHANNEL = "member_changed"


async def changed(conn: AsyncConnection, member_id: UUID) -> None:
    """Sent only if the transaction commits."""
    await conn.execute(text("SELECT pg_notify(:c, :m)"), {"c": CHANNEL, "m": str(member_id)})


class Live:
    def __init__(self, s: Settings) -> None:
        self._settings = s
        self._waiting: dict[str, set[asyncio.Event]] = defaultdict(set)
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    @contextlib.contextmanager
    def subscribe(self, member_id: UUID):  # type: ignore[no-untyped-def]
        event, key = asyncio.Event(), str(member_id)
        self._waiting[key].add(event)
        try:
            yield event
        finally:
            self._waiting[key].discard(event)
            if not self._waiting[key]:
                del self._waiting[key]

    async def _listen(self) -> None:
        s = self._settings
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    host=s.db_host, port=s.db_port, dbname=s.db_name, user=APP_ROLE,
                    password=s.db_app_password.get_secret_value(), autocommit=True,
                ) as conn:
                    await conn.execute(f"LISTEN {CHANNEL}")
                    # Something may have changed while disconnected, so refresh everyone.
                    for events in list(self._waiting.values()):
                        for event in events:
                            event.set()
                    async for note in conn.notifies():
                        for event in self._waiting.get(note.payload, ()):
                            event.set()
            except psycopg.Error as error:
                log.warning("Live updates disconnected (%s). Retrying.", type(error).__name__)
                await asyncio.sleep(2)
