"""Moves announcements from the outbox to Temporal.

It signs in with a role that can read the outbox and nothing else. An event is deleted only after
Temporal has it, so one may be delivered twice: every workflow treats a signal as "look again".
"""

import asyncio
import contextlib
import logging

import psycopg
from temporalio.client import Client
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from .agent import MemberRef, RecordingRef
from .config import Settings
from .db import RELAY_ROLE
from .outbox import CHANNEL
from .push import PushRef
from .recordings import FilesRef
from .telemetry import continuing, outbox_waiting
from .workflows import QUEUE, Attempt, Conversation, Notify, RelativeInbox, RemoveFiles

log = logging.getLogger(__name__)


async def deliver(client: Client, kind: str, family_id: str, member_id: str, ref: str) -> None:
    who = MemberRef(family_id, member_id)
    if kind == "message":
        await client.start_workflow(Conversation.run, who, id=f"chat-{member_id}", task_queue=QUEUE, start_signal="poke")
    elif kind == "request":
        await client.start_workflow(RelativeInbox.run, who, id=f"inbox-{member_id}", task_queue=QUEUE, start_signal="poke")
    elif kind == "reply":
        try:
            await client.get_workflow_handle(f"request-{ref}").signal("poke")
        except RPCError as error:
            if error.status != RPCStatusCode.NOT_FOUND:  # not found: it already finished
                raise
    else:
        # These run once. A repeat delivery finds the first one already there.
        with contextlib.suppress(WorkflowAlreadyStartedError):
            if kind == "attempt":
                await client.start_workflow(
                    Attempt.run, RecordingRef(family_id, member_id, ref), id=f"attempt-{ref}", task_queue=QUEUE)
            elif kind == "push":
                await client.start_workflow(Notify.run, PushRef(family_id, member_id), id=f"push-{ref}", task_queue=QUEUE)
            elif kind == "remove":
                await client.start_workflow(
                    RemoveFiles.run, FilesRef(family_id, ref), id=f"remove-{ref or family_id}", task_queue=QUEUE)


async def relay(s: Settings, client: Client) -> None:
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(
                host=s.db_host, port=s.db_port, dbname=s.db_name, user=RELAY_ROLE,
                password=s.db_relay_password.get_secret_value(), autocommit=True,
            ) as conn:
                await conn.execute(f"LISTEN {CHANNEL}")
                while True:
                    batch = await (await conn.execute(
                        "SELECT id, kind, family_id::text, coalesce(member_id::text, ''), ref, trace FROM outbox ORDER BY id LIMIT 100"
                    )).fetchall()
                    outbox_waiting.set(len(batch))
                    for event, *rest, parent in batch:
                        with continuing(parent):
                            await deliver(client, *rest)
                        await conn.execute("DELETE FROM outbox WHERE id = %s", [event])
                    if not batch:
                        with contextlib.suppress(StopAsyncIteration):
                            await anext(conn.notifies(timeout=10))
        except (psycopg.Error, RPCError) as error:
            log.warning("Relay paused (%s). Retrying.", type(error).__name__)
            await asyncio.sleep(2)
