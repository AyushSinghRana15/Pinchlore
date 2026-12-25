"""Announces a change to the workflows, in the same transaction as the change itself."""

from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection

from .db import run
from .telemetry import trace_parent

CHANNEL = "outbox"
Kind = Literal["message", "request", "reply", "push", "attempt", "remove"]


async def emit(conn: AsyncConnection, family_id: UUID, kind: Kind, *, member_id: UUID | None = None, ref: object = "") -> None:
    await run(
        conn, "INSERT INTO outbox (family_id, member_id, kind, ref, trace) VALUES (:f, :m, :k, :r, :t)",
        f=family_id, m=member_id, k=kind, r=str(ref), t=trace_parent(),
    )
    await run(conn, "SELECT pg_notify(:c, '')", c=CHANNEL)
