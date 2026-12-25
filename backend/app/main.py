import asyncio
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import available_timezones

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy import text

from . import library, push, telemetry, uploads
from .auth import (
    Db,
    Me,
    Organiser,
    SignedIn,
    cookie_name,
    find_session,
    hash_token,
    make_invite,
    start_session,
)
from .config import settings
from .db import Database, one, rows, run, the, use_family
from .live import Live, changed
from .media import Storage
from .outbox import emit
from .phrases import ENGLISH

HEARTBEAT = 25.0
FAMILIES_PER_HOUR = 10


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.db = Database(settings())
    app.state.live = Live(settings())
    app.state.storage = Storage(settings().media_root)
    app.state.created = defaultdict(deque)
    app.state.live.start()
    yield
    await app.state.live.stop()
    await app.state.db.engine.dispose()


app = FastAPI(title="Pinchlore API", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")


telemetry.start("api", settings().otel_exporter_otlp_endpoint)
telemetry.watch(app)
app.include_router(uploads.router)
app.include_router(library.router)
app.include_router(push.router)


@app.middleware("http")
async def same_site_only(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Another website must not be able to act using a visitor's session."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin != settings().public_url:
        return JSONResponse({"detail": "This request came from another site."}, 403)
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _known_timezone(name: str) -> str:
    if name not in available_timezones():
        raise ValueError("Unknown time zone")
    return name


Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Language = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Timezone = Annotated[str, StringConstraints(max_length=60), AfterValidator(_known_timezone)]
Token = Annotated[str, StringConstraints(min_length=20, max_length=200)]


class Person(BaseModel):
    name: Short
    relation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    language: Language = "English"


class You(Person):
    timezone: Timezone = "UTC"


class NewFamily(BaseModel):
    family_name: Short
    you: You


class Member(Person):
    id: UUID
    organiser: bool
    joined: bool


class Wanted(BaseModel):
    recipe_id: UUID
    dish: str


class Family(BaseModel):
    name: str
    agent_name: str
    practice: bool  # replies are scripted, not from the AI
    video_wanted: Wanted | None  # what this person is being asked to film
    agreed: bool  # to how recordings are used
    push_key: str | None
    me: UUID
    members: list[Member]


class Invite(BaseModel):
    member_id: UUID
    link: str


class InviteToken(BaseModel):
    token: Token


class InvitePreview(BaseModel):
    family_name: str
    name: str


class NewMessage(BaseModel):
    body: Body
    client_id: UUID


class Clips(BaseModel):
    lesson: UUID | None
    lesson_seconds: float | None
    attempt: UUID
    attempt_seconds: float | None


class Message(BaseModel):
    id: int
    sender: Literal["member", "agent"]
    body: str
    recipe_id: UUID | None
    card: bool  # show the recipe with this message
    recording: UUID | None  # a voice message
    clips: Clips | None  # a question about someone's try, with both videos
    created_at: datetime


class SignOutOthers(BaseModel):
    sign_out_devices: bool = False


@app.get("/api/health")
async def health(db: Db) -> dict[str, str]:
    async with db.engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/families", status_code=201)
async def create_family(new: NewFamily, request: Request, response: Response, db: Db) -> None:
    recent: deque[float] = request.app.state.created[request.client.host if request.client else ""]
    now = time.monotonic()
    while recent and recent[0] < now - 3600:
        recent.popleft()
    if len(recent) >= FAMILIES_PER_HOUR:
        raise HTTPException(429, "Too many new families from here. Try again in an hour.")
    recent.append(now)
    family_id = uuid4()
    async with db.family(family_id) as conn:
        agent = settings().agent_name
        await conn.execute(
            text("INSERT INTO families (id, name, agent_name) VALUES (:f, :n, :a)"),
            {"f": family_id, "n": new.family_name, "a": agent},
        )
        member_id = await _add_member(conn, family_id, new.family_name, agent, new.you, organiser=True)
        await conn.execute(text("UPDATE members SET timezone = :t WHERE id = :m"), {"t": new.you.timezone, "m": member_id})
        await start_session(conn, response, family_id, member_id)


async def _add_member(conn, family_id: UUID, family: str, agent: str, p: Person, *, organiser: bool) -> UUID:  # type: ignore[no-untyped-def]
    member_id = uuid4()
    await conn.execute(
        text("""INSERT INTO members (id, family_id, name, relation, language, organiser)
                VALUES (:m, :f, :n, :r, :l, :o)"""),
        {"m": member_id, "f": family_id, "n": p.name, "r": p.relation, "l": p.language, "o": organiser},
    )
    if p.language.lower() == "english":
        await _agent_says(conn, family_id, member_id, ENGLISH["welcome"].format(name=p.name, agent=agent, family=family))
    else:  # the agent welcomes them in their own language
        await emit(conn, family_id, "message", member_id=member_id)
    return member_id


async def _agent_says(conn, family_id: UUID, member_id: UUID, body: str) -> None:  # type: ignore[no-untyped-def]
    await conn.execute(
        text("INSERT INTO messages (family_id, member_id, sender, body) VALUES (:f, :m, 'agent', :b)"),
        {"f": family_id, "m": member_id, "b": body},
    )
    await changed(conn, member_id)


@app.get("/api/family")
async def get_family(me: SignedIn, db: Db) -> Family:
    async with db.family(me.family_id) as conn:
        family = (await conn.execute(text("SELECT name, agent_name FROM families"))).one()
        members = (await conn.execute(text("""
            SELECT id, name, relation, language, organiser,
                   EXISTS (SELECT 1 FROM sessions s WHERE s.member_id = m.id) AS joined
            FROM members m ORDER BY created_at, id"""))).mappings()
        mine = await the(conn, "SELECT video_consent_at IS NOT NULL AS agreed FROM members WHERE id = :m", m=me.member_id)
        wanted = await one(conn, """SELECT r.id, r.dish FROM requests q JOIN recipes r ON r.id = q.recipe_id
                                    WHERE q.teacher_id = :m AND q.state = 'waiting_video'""", m=me.member_id)
        return Family(
            video_wanted=Wanted(recipe_id=wanted.id, dish=wanted.dish) if wanted else None,
            agreed=mine.agreed, push_key=push.public_key(settings()),
            name=family.name, agent_name=family.agent_name, me=me.member_id, practice=settings().ai_mode == "scripted",
            members=[Member(**m) for m in members],
        )


class MySettings(BaseModel):
    timezone: Timezone | None = None
    agree_to_recordings: Literal[True] | None = None


class Farewell(BaseModel):
    name: Short  # typed by hand, to be sure


@app.post("/api/me", status_code=204)
async def update_me(new: MySettings, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        if new.timezone:  # keeps reminders in this person's daytime
            await run(conn, "UPDATE members SET timezone = :t WHERE id = :m", t=new.timezone, m=me.member_id)
        if new.agree_to_recordings:
            await run(conn, "UPDATE members SET video_consent_at = coalesce(video_consent_at, now()) WHERE id = :m", m=me.member_id)


@app.post("/api/me/delete", status_code=204)
async def delete_me(goodbye: Farewell, me: SignedIn, db: Db) -> None:
    """Removes this person, every recipe they taught, and all their messages and recordings."""
    if me.organiser:
        raise HTTPException(409, "You run this family's space. You can delete the whole space instead.")
    async with db.family(me.family_id) as conn:
        name = (await the(conn, "SELECT name FROM members WHERE id = :m", m=me.member_id)).name
        if goodbye.name.lower() != name.lower():
            raise HTTPException(422, "That isn't your name.")
        for c in await rows(conn, """SELECT id FROM recordings WHERE member_id = :m
                                     OR recipe_id IN (SELECT id FROM recipes WHERE teacher_id = :m)""", m=me.member_id):
            await emit(conn, me.family_id, "remove", ref=c.id)
        for q in await rows(conn, "SELECT id FROM requests WHERE teacher_id = :m AND closed_at IS NULL", m=me.member_id):
            await emit(conn, me.family_id, "reply", ref=q.id)
        await run(conn, "DELETE FROM members WHERE id = :m", m=me.member_id)


@app.post("/api/family/delete", status_code=204)
async def delete_family(goodbye: Farewell, me: Organiser, db: Db) -> None:
    """Removes everything the family ever saved."""
    async with db.family(me.family_id) as conn:
        name = (await the(conn, "SELECT name FROM families")).name
        if goodbye.name.lower() != name.lower():
            raise HTTPException(422, "That isn't your family's name.")
        for q in await rows(conn, "SELECT id FROM requests WHERE closed_at IS NULL"):
            await emit(conn, me.family_id, "reply", ref=q.id)
        await emit(conn, me.family_id, "remove")
        await run(conn, "DELETE FROM families WHERE id = :f", f=me.family_id)


@app.post("/api/members", status_code=201)
async def add_member(person: Person, me: Organiser, db: Db) -> Invite:
    async with db.family(me.family_id) as conn:
        family = (await conn.execute(text("SELECT name, agent_name FROM families"))).one()
        member_id = await _add_member(conn, me.family_id, family.name, family.agent_name, person, organiser=False)
        return Invite(member_id=member_id, link=await make_invite(conn, me.family_id, member_id))


@app.post("/api/members/{member_id}/invite", status_code=201)
async def new_invite(member_id: UUID, options: SignOutOthers, me: Organiser, db: Db) -> Invite:
    """For a new or lost phone. The member is told, so nobody can use this unnoticed."""
    async with db.family(me.family_id) as conn:
        found = (await conn.execute(text("SELECT 1 FROM members WHERE id = :m"), {"m": member_id})).scalar()
        if not found:
            raise HTTPException(404, "That person isn't in your family.")
        if options.sign_out_devices:
            await conn.execute(text("DELETE FROM sessions WHERE member_id = :m"), {"m": member_id})
        link = await make_invite(conn, me.family_id, member_id)
        await _agent_says(conn, me.family_id, member_id, "The family organiser made a new sign-in link for you.")
        return Invite(member_id=member_id, link=link)


EXPIRED = "This invite has expired or was already used. Ask your family organiser for a new one."


@app.post("/api/invites/preview")
async def preview_invite(invite: InviteToken, db: Db) -> InvitePreview:
    async with db.token(hash_token(invite.token)) as conn:
        row = (await conn.execute(
            text("SELECT family_id, member_id FROM invites WHERE used_at IS NULL AND expires_at > now()")
        )).one_or_none()
        if row is None:
            raise HTTPException(404, EXPIRED)
        await use_family(conn, row.family_id)
        found = (await conn.execute(
            text("SELECT f.name AS family_name, m.name FROM members m JOIN families f ON f.id = m.family_id WHERE m.id = :m"),
            {"m": row.member_id},
        )).one()
        return InvitePreview(family_name=found.family_name, name=found.name)


@app.post("/api/invites/accept", status_code=204)
async def accept_invite(invite: InviteToken, response: Response, db: Db) -> None:
    token_hash = hash_token(invite.token)
    async with db.token(token_hash) as conn:
        family_id = (await conn.execute(text("SELECT family_id FROM invites"))).scalar()
        if family_id is None:
            raise HTTPException(404, EXPIRED)
        await use_family(conn, family_id)
        # One statement checks and uses the invite, so two devices can't both get in.
        member_id = (await conn.execute(
            text("""UPDATE invites SET used_at = now()
                    WHERE token_hash = :h AND used_at IS NULL AND expires_at > now() RETURNING member_id"""),
            {"h": token_hash},
        )).scalar()
        if member_id is None:
            raise HTTPException(404, EXPIRED)
        await start_session(conn, response, family_id, member_id)


@app.post("/api/sign-out", status_code=204)
async def sign_out(me: SignedIn, response: Response, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await conn.execute(text("DELETE FROM sessions WHERE token_hash = :h"), {"h": me.token_hash})
    response.delete_cookie(cookie_name(), path="/", secure=settings().secure, httponly=True, samesite="lax")


@app.get("/api/messages")
async def get_messages(me: SignedIn, db: Db, after: int = 0) -> list[Message]:
    """The newest 200 messages in this member's own private chat."""
    async with db.family(me.family_id) as conn:
        rows = (await conn.execute(
            text("""SELECT m.id, m.sender, m.body, m.recipe_id, m.card, m.created_at,
                           CASE WHEN c.kind = 'voice' THEN c.id END AS recording,
                           CASE WHEN q.attempt_id IS NOT NULL THEN jsonb_build_object(
                               'attempt', q.attempt_id, 'attempt_seconds', q.attempt_seconds, 'lesson_seconds', q.lesson_seconds,
                               'lesson', (SELECT id FROM recordings l WHERE l.recipe_id = q.recipe_id AND l.kind = 'lesson'
                                          AND l.state = 'ready' ORDER BY l.created_at DESC LIMIT 1)) END AS clips
                    FROM messages m LEFT JOIN recordings c ON c.id = m.recording_id LEFT JOIN questions q ON q.id = m.question_id
                    WHERE m.member_id = :m AND m.id > :after ORDER BY m.id DESC LIMIT 200"""),
            {"m": me.member_id, "after": after},
        )).mappings()
        return [Message(**r) for r in rows][::-1]


@app.post("/api/messages", status_code=202)
async def send_message(new: NewMessage, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        # client_id makes a retry on a bad connection harmless.
        await conn.execute(
            text("""INSERT INTO messages (family_id, member_id, sender, body, client_id)
                    VALUES (:f, :m, 'member', :b, :c) ON CONFLICT (member_id, client_id) DO NOTHING"""),
            {"f": me.family_id, "m": me.member_id, "b": new.body, "c": new.client_id},
        )
        await emit(conn, me.family_id, "message", member_id=me.member_id)
        await changed(conn, me.member_id)


@app.get("/api/events", response_class=StreamingResponse)
async def events(request: Request, me: SignedIn, db: Db) -> StreamingResponse:
    return StreamingResponse(_events(request, me, db), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


async def _events(request: Request, me: Me, db: Database) -> AsyncIterator[str]:
    live: Live = request.app.state.live
    with live.subscribe(me.member_id) as event:
        yield "data: ready\n\n"
        while True:
            try:
                await asyncio.wait_for(event.wait(), HEARTBEAT)
                event.clear()
                yield "data: changed\n\n"
            except TimeoutError:
                if await find_session(db, me.token_hash) is None:  # signed out elsewhere
                    return
                yield ": still here\n\n"
