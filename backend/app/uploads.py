"""Resumable uploads, following the tus protocol (tus.io), so a lost connection doesn't lose a long video."""

import asyncio
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.requests import ClientDisconnect

from .auth import Db, Me, SignedIn
from .db import one, run, the
from .live import changed
from .media import Storage
from .outbox import emit

router = APIRouter()
LIMITS = {"lesson": 2_000_000_000, "attempt": 2_000_000_000, "voice": 25_000_000}
_busy: set[UUID] = set()  # one API process, so this is enough to stop two writers


class NewRecording(BaseModel):
    kind: Literal["lesson", "attempt", "voice"]
    size: Annotated[int, Field(gt=0)]
    recipe_id: UUID | None = None


class Recording(BaseModel):
    id: UUID


def storage(request: Request) -> Storage:
    found: Storage = request.app.state.storage
    return found


@router.post("/api/recordings", status_code=201)
async def start_recording(new: NewRecording, me: SignedIn, db: Db, request: Request) -> Recording:
    if new.size > LIMITS[new.kind]:
        raise HTTPException(413, "That file is too big. Try a shorter video." if new.kind != "voice" else "That message is too long.")
    if not storage(request).room_for(new.size):
        raise HTTPException(507, "There's no room for new videos right now. Please try again later.")
    async with db.family(me.family_id) as conn:
        agreed = await one(conn, "SELECT 1 FROM members WHERE id = :m AND video_consent_at IS NOT NULL", m=me.member_id)
        if not agreed:
            raise HTTPException(403, "Please read and accept how recordings are used first.")
        if new.kind == "lesson" and not await _wanted(conn, me, new.recipe_id):
            raise HTTPException(409, "Nobody is waiting for that video right now.")
        if new.kind == "attempt" and not await one(
            conn, "SELECT 1 FROM recipes WHERE id = :r AND published_at IS NOT NULL AND teacher_id <> :m",
            r=new.recipe_id, m=me.member_id
        ):
            raise HTTPException(404, "You can't add a try to that recipe.")
        made = await the(conn, """INSERT INTO recordings (family_id, member_id, recipe_id, kind, size)
                                  VALUES (:f, :m, :r, :k, :s) RETURNING id""",
                         f=me.family_id, m=me.member_id, r=new.recipe_id if new.kind != "voice" else None, k=new.kind, s=new.size)
        return Recording(id=made.id)


async def _wanted(conn: AsyncConnection, me: Me, recipe_id: UUID | None) -> bool:
    found = await one(conn, """SELECT id FROM requests WHERE teacher_id = :m AND recipe_id = :r AND kind = 'recipe'
                               AND state = 'waiting_video' FOR UPDATE""", m=me.member_id, r=recipe_id)
    return found is not None


async def _mine(db: Db, me: Me, recording_id: UUID) -> tuple[int, int]:
    async with db.family(me.family_id) as conn:
        found = await one(conn, "SELECT size, received FROM recordings WHERE id = :i AND member_id = :m AND state = 'uploading'",
                          i=recording_id, m=me.member_id)
    if found is None:
        raise HTTPException(404, "That upload no longer exists.")
    return found.size, found.received


@router.head("/api/recordings/{recording_id}/data", include_in_schema=False)
async def upload_progress(recording_id: UUID, me: SignedIn, db: Db) -> Response:
    size, received = await _mine(db, me, recording_id)
    return Response(headers={"Tus-Resumable": "1.0.0", "Upload-Length": str(size), "Upload-Offset": str(received)})


@router.patch("/api/recordings/{recording_id}/data", include_in_schema=False)
async def add_to_upload(
    recording_id: UUID, me: SignedIn, db: Db, request: Request, upload_offset: Annotated[int, Header()],
    content_type: Annotated[str, Header()],
) -> Response:
    if content_type != "application/offset+octet-stream":
        raise HTTPException(415, "Unexpected upload format.")
    if recording_id in _busy:
        raise HTTPException(423, "This upload is already running.")
    _busy.add(recording_id)
    try:
        size, received = await _mine(db, me, recording_id)
        if upload_offset != received:
            raise HTTPException(409, "The upload is at a different place.")
        path = storage(request).upload(me.family_id, recording_id)
        if received and not path.exists():
            raise HTTPException(410, "That upload expired. Please start again.")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            received = await _write(path, received, size, request)
        finally:
            received = min(size, path.stat().st_size) if path.exists() else received
            async with db.family(me.family_id) as conn:
                await run(conn, "UPDATE recordings SET received = :n WHERE id = :i", n=received, i=recording_id)
        if received == size:
            await _finish(db, me, recording_id, storage(request))
        return Response(status_code=204, headers={"Tus-Resumable": "1.0.0", "Upload-Offset": str(received)})
    finally:
        _busy.discard(recording_id)


async def _write(path: Path, start: int, size: int, request: Request) -> int:
    with path.open("r+b" if path.exists() else "wb") as file:  # noqa: ASYNC230, ASYNC240 - writes go through a thread below
        file.seek(start)
        file.truncate()  # anything past this point was written but never confirmed
        at = start
        try:
            async for chunk in request.stream():
                if at + len(chunk) > size:
                    raise HTTPException(413, "More was sent than announced.")
                await asyncio.to_thread(file.write, chunk)
                at += len(chunk)
        except ClientDisconnect:
            pass  # they will carry on from here
        return at


async def _finish(db: Db, me: Me, recording_id: UUID, files: Storage) -> None:
    async with db.family(me.family_id) as conn:
        done = await one(conn, """UPDATE recordings SET state = 'uploaded' WHERE id = :i AND state = 'uploading'
                                  RETURNING kind, recipe_id""", i=recording_id)
        if done is None:
            return
        if done.kind == "lesson" and not await _wanted(conn, me, done.recipe_id):
            await run(conn, "UPDATE recordings SET state = 'failed' WHERE id = :i", i=recording_id)
            files.remove(me.family_id, recording_id)
            return
        text = {"lesson": "Sent a video", "attempt": "Sent my try", "voice": "Voice message"}[done.kind]
        # Only a voice message needs understanding. Videos have their own path.
        await run(conn, """INSERT INTO messages (family_id, member_id, sender, body, recipe_id, recording_id, handled_at)
                           VALUES (:f, :m, 'member', :b, :r, :c, CASE WHEN :voice THEN NULL ELSE now() END)""",
                  f=me.family_id, m=me.member_id, b=text, r=done.recipe_id, c=recording_id, voice=done.kind == "voice")
        await changed(conn, me.member_id)
        if done.kind == "lesson":
            request = await the(conn, """UPDATE requests SET state = 'processing' WHERE teacher_id = :m AND recipe_id = :r
                                         AND state = 'waiting_video' RETURNING id""", m=me.member_id, r=done.recipe_id)
            await emit(conn, me.family_id, "reply", ref=request.id)
        elif done.kind == "attempt":
            await emit(conn, me.family_id, "attempt", member_id=me.member_id, ref=recording_id)
        else:
            await emit(conn, me.family_id, "message", member_id=me.member_id)
