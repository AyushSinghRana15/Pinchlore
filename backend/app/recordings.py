"""Workflow steps for videos and voice messages. They run in the media worker, away from the API."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any
from uuid import UUID

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncConnection
from temporalio import activity

from .agent import MEMBERS, Desk, MemberRef, RecordingRef, RequestRef
from .brain import Said, Speech
from .db import Database, one, rows, run
from .media import MAX_MINUTES, BadMedia, Storage, audio_parts, prepare_video, prepare_voice
from .openrouter import paying
from .phrases import Phrasebook
from .telemetry import video_seconds

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FilesRef:
    family_id: str
    recording_id: str  # empty removes everything the family had


@asynccontextmanager
async def beating() -> AsyncIterator[None]:
    """Tells Temporal this long step is alive, so a crashed worker is noticed within a minute."""

    async def beat() -> None:
        while True:
            activity.heartbeat()
            await asyncio.sleep(10)

    task = asyncio.create_task(beat())
    try:
        yield
    finally:
        task.cancel()


class Recordings:
    def __init__(self, db: Database, storage: Storage, speech: Speech, book: Phrasebook) -> None:
        self.db, self.storage, self.speech, self.book = db, storage, speech, book

    async def _members(self, conn: AsyncConnection) -> Sequence[Row[Any]]:
        return await rows(conn, MEMBERS)

    async def _words(self, family: UUID, recipe: UUID | None, source: Path) -> list[Said]:
        with paying(family, recipe):
            return await self.speech.transcribe(await audio_parts(source, source.parent))

    async def _video(self, family: UUID, found: Row[Any]) -> None:
        """Converts once. A repeat after a crash picks up from what is already saved."""
        started = monotonic()
        folder = self.storage.folder(family, found.id)
        if found.state == "uploaded":
            seconds = await prepare_video(self.storage.upload(family, found.id), folder)
            async with self.db.family(family) as conn:
                await run(conn, "UPDATE recordings SET state = 'ready', seconds = :s WHERE id = :i", s=seconds, i=found.id)
            self.storage.upload(family, found.id).unlink(missing_ok=True)
            video_seconds.record(monotonic() - started, {"kind": found.kind})
        said = await self._words(family, found.recipe_id, self.storage.video(family, found.id))
        async with self.db.family(family) as conn:
            await run(conn, "UPDATE recordings SET transcript = CAST(:t AS jsonb) WHERE id = :i",
                      t=json.dumps([s.model_dump() for s in said], ensure_ascii=False), i=found.id)

    async def _reject(self, conn: AsyncConnection, family: UUID, found: Row[Any], key: str) -> None:
        await run(conn, "UPDATE recordings SET state = 'failed' WHERE id = :i", i=found.id)
        members = await self._members(conn)
        await self.book.load({m.language for m in members})
        await Desk(conn, family, members, self.book).say(found.member_id, key, minutes=MAX_MINUTES)

    @activity.defn
    async def process_lesson(self, ref: RequestRef) -> None:
        family, request = UUID(ref.family_id), UUID(ref.request_id)
        async with beating():
            async with self.db.family(family) as conn:
                found = await one(conn, """SELECT c.id, c.state, c.kind, c.member_id, c.recipe_id FROM requests q
                    JOIN recordings c ON c.recipe_id = q.recipe_id AND c.kind = 'lesson' AND c.state IN ('uploaded', 'ready')
                    WHERE q.id = :r AND q.state = 'processing' ORDER BY c.created_at DESC LIMIT 1""", r=request)
            if found is None:
                return
            try:
                await self._video(family, found)
            except BadMedia as problem:
                async with self.db.family(family) as conn:
                    await self._reject(conn, family, found, problem.key)
                    await run(conn, "UPDATE requests SET state = 'waiting_video' WHERE id = :r AND state = 'processing'", r=request)
                self.storage.remove(family, found.id)
                return
            async with self.db.family(family) as conn:
                await run(conn, "UPDATE requests SET state = 'studying' WHERE id = :r AND state = 'processing'", r=request)

    @activity.defn
    async def process_attempt(self, ref: RecordingRef) -> bool:
        """Returns False if the video could not be used."""
        family = UUID(ref.family_id)
        async with beating():
            async with self.db.family(family) as conn:
                found = await one(conn, "SELECT id, state, kind, member_id, recipe_id FROM recordings WHERE id = :i",
                                  i=UUID(ref.recording_id))
            if found is None or found.state not in ("uploaded", "ready"):
                return False
            try:
                await self._video(family, found)
                return True
            except BadMedia as problem:
                async with self.db.family(family) as conn:
                    await self._reject(conn, family, found, problem.key)
                self.storage.remove(family, found.id)
                return False

    @activity.defn
    async def hear(self, ref: MemberRef) -> None:
        """Turns this member's oldest waiting voice message into words."""
        family = UUID(ref.family_id)
        async with beating():
            async with self.db.family(family) as conn:
                found = await one(conn, """SELECT c.id, c.state, c.kind, c.member_id, c.recipe_id, m.id AS message_id FROM messages m
                    JOIN recordings c ON c.id = m.recording_id WHERE m.member_id = :m AND m.sender = 'member'
                    AND m.handled_at IS NULL AND c.state = 'uploaded' ORDER BY m.id LIMIT 1""", m=UUID(ref.member_id))
            if found is None:
                return
            source, folder = self.storage.upload(family, found.id), self.storage.folder(family, found.id)
            words, seconds = "", 0.0
            try:
                seconds = await prepare_voice(source, folder)
                said = await self._words(family, None, self.storage.voice(family, found.id))
                words = " ".join(s.text for s in said).strip()[:4000]
            except BadMedia:
                log.info("A voice message could not be opened")
            async with self.db.family(family) as conn:
                if words:
                    await run(conn, "UPDATE messages SET body = :b WHERE id = :i", b=words, i=found.message_id)
                    await run(conn, "UPDATE recordings SET state = 'ready', seconds = :s WHERE id = :i", s=seconds, i=found.id)
                else:
                    await run(conn, "UPDATE messages SET handled_at = now() WHERE id = :i", i=found.message_id)
                    await self._reject(conn, family, found, "bad_voice")
            source.unlink(missing_ok=True)

    @activity.defn
    async def remove_files(self, ref: FilesRef) -> None:
        recording = UUID(ref.recording_id) if ref.recording_id else None
        await asyncio.to_thread(self.storage.remove, UUID(ref.family_id), recording)

    def steps(self) -> list[Any]:
        return [self.process_lesson, self.process_attempt, self.hear, self.remove_files]
