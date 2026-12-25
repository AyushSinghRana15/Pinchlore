"""The family's recipes: reading, correcting, trying and deleting them."""

import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from .agent import MEMBERS, OPEN, Agent, Desk
from .auth import Db, SignedIn
from .brain import Difference, Guide
from .db import one, rows, run, the
from .outbox import emit
from .phrases import Phrasebook
from .uploads import storage

router = APIRouter()
MAX_ASKS = 2
GONE = "That recipe isn't here. It may have been deleted, or isn't finished yet."
LATEST = "JOIN LATERAL (SELECT id, guide FROM recipe_versions WHERE recipe_id = r.id ORDER BY id DESC LIMIT 1) v ON true"


class RecipeCard(BaseModel):
    id: UUID
    title: str
    dish: str
    summary: str
    teacher: str
    poster: UUID | None
    to_check: int
    mine: bool
    social: bool  # shared with everyone, not only the family


class Version(BaseModel):
    id: int
    reason: str
    created_at: datetime


class Told(BaseModel):
    question: str
    answer: str
    asked_by: str | None
    answered_at: datetime


class Noticed(Difference):
    asked: bool


class Attempt(BaseModel):
    id: UUID
    state: Literal["uploading", "uploaded", "ready", "failed"]
    compared: bool
    differences: list[Noticed]
    created_at: datetime


class Shared(BaseModel):
    post_id: UUID
    picture: bool
    video: bool
    outdated: bool  # the family's recipe has changed since
    hidden: bool  # after reports, until it has been checked


class Recipe(BaseModel):
    id: UUID
    dish: str
    teacher: str
    mine: bool
    version: int
    guide: Guide
    check: list[str]
    lesson: UUID | None
    lesson_seconds: float | None
    told: list[Told]
    versions: list[Version]
    attempts: list[Attempt]
    shared: Shared | None  # None means only the family can see it
    asks_left: int  # how many more questions this person's newest try may send


class Correction(BaseModel):
    base: int  # the version being corrected, so two edits can't overwrite each other
    guide: Guide


class Ask(BaseModel):
    difference: int


@router.get("/api/recipes")
async def list_recipes(me: SignedIn, db: Db, search: Annotated[str, StringConstraints(max_length=80)] = "") -> list[RecipeCard]:
    async with db.family(me.family_id) as conn:
        found = await rows(conn, f"""
            SELECT r.id, r.dish, r.teacher_id, m.name AS teacher, v.guide,
                   (SELECT id FROM recordings c WHERE c.recipe_id = r.id AND c.kind = 'lesson' AND c.state = 'ready'
                    ORDER BY created_at DESC LIMIT 1) AS poster,
                   EXISTS (SELECT 1 FROM posts p WHERE p.recipe_id = r.id) AS social
            FROM recipes r JOIN members m ON m.id = r.teacher_id {LATEST}
            WHERE r.published_at IS NOT NULL
              AND (:q = '' OR concat_ws(' ', r.dish, m.name, v.guide::text) ILIKE '%' || :q || '%')
            ORDER BY r.published_at DESC LIMIT 500""", q=search.strip().replace("%", "").replace("_", " "))
        return [RecipeCard(
            id=r.id, title=r.guide["title"], dish=r.dish, summary=r.guide["summary"], teacher=r.teacher, poster=r.poster,
            to_check=len(r.guide.get("check", [])), mine=r.teacher_id == me.member_id, social=r.social) for r in found]


@router.get("/api/recipes/{recipe_id}")
async def get_recipe(recipe_id: UUID, me: SignedIn, db: Db) -> Recipe:
    async with db.family(me.family_id) as conn:
        r = await one(conn, f"""SELECT r.id, r.dish, r.teacher_id, m.name AS teacher, v.id AS version, v.guide
            FROM recipes r JOIN members m ON m.id = r.teacher_id {LATEST}
            WHERE r.id = :r AND r.published_at IS NOT NULL""", r=recipe_id)
        if r is None:
            raise HTTPException(404, GONE)
        lesson = await one(conn, """SELECT id, seconds FROM recordings WHERE recipe_id = :r AND kind = 'lesson' AND state = 'ready'
                                    ORDER BY created_at DESC LIMIT 1""", r=recipe_id)
        told = await rows(conn, """SELECT q.body, q.answer, m.name, q.answered_at FROM questions q
                                   LEFT JOIN members m ON m.id = q.asked_by
                                   WHERE q.recipe_id = :r AND q.answer IS NOT NULL ORDER BY q.answered_at""", r=recipe_id)
        versions = await rows(conn, """SELECT id, reason, created_at FROM recipe_versions WHERE recipe_id = :r
                                       ORDER BY id DESC LIMIT 100""", r=recipe_id)
        tries = await rows(conn, """SELECT id, state, differences, created_at FROM recordings WHERE recipe_id = :r AND member_id = :m
                                    AND kind = 'attempt' AND state <> 'uploading' ORDER BY created_at DESC LIMIT 20""",
                           r=recipe_id, m=me.member_id)
        post = await one(conn, """SELECT id, picture IS NOT NULL AS picture, video IS NOT NULL AS video, version, hidden_at FROM posts
                                  WHERE recipe_id = :r""", r=recipe_id)
        return Recipe(
            shared=Shared(post_id=post.id, picture=post.picture, video=post.video, outdated=post.version != r.version,
                          hidden=post.hidden_at is not None) if post else None,
            id=r.id, dish=r.dish, teacher=r.teacher, mine=r.teacher_id == me.member_id, version=r.version,
            guide=Guide.model_validate(r.guide), check=r.guide.get("check", []),
            lesson=lesson.id if lesson else None, lesson_seconds=lesson.seconds if lesson else None,
            told=[Told(question=t.body, answer=t.answer, asked_by=t.name, answered_at=t.answered_at) for t in told],
            versions=[Version(id=v.id, reason=v.reason, created_at=v.created_at) for v in versions],
            attempts=[Attempt(id=t.id, state=t.state, compared=t.differences is not None, created_at=t.created_at, differences=[
                Noticed.model_validate({"asked": False, **d}) for d in t.differences or []]) for t in tries],
            asks_left=MAX_ASKS - sum(bool(d.get("asked")) for d in (tries[0].differences or [])) if tries else 0,
        )


@router.get("/api/recipes/{recipe_id}/versions/{version_id}")
async def get_version(recipe_id: UUID, version_id: int, me: SignedIn, db: Db) -> Guide:
    async with db.family(me.family_id) as conn:
        found = await one(conn, """SELECT v.guide FROM recipe_versions v JOIN recipes r ON r.id = v.recipe_id
            WHERE v.id = :v AND r.id = :r AND r.published_at IS NOT NULL""", v=version_id, r=recipe_id)
        if found is None:
            raise HTTPException(404, GONE)
        return Guide.model_validate(found.guide)


@router.put("/api/recipes/{recipe_id}", status_code=204)
async def correct_recipe(recipe_id: UUID, new: Correction, me: SignedIn, db: Db) -> None:
    """Only the person who taught it can change it. Saving also confirms every amount."""
    async with db.family(me.family_id) as conn:
        r = await one(conn, f"""SELECT r.teacher_id, v.id AS version, v.guide FROM recipes r {LATEST}
                                WHERE r.id = :r AND r.published_at IS NOT NULL FOR UPDATE OF r""", r=recipe_id)
        if r is None:
            raise HTTPException(404, GONE)
        if r.teacher_id != me.member_id:
            raise HTTPException(403, "Only the person who taught this recipe can change it.")
        if r.version != new.base:
            raise HTTPException(409, "This recipe changed while you were editing. Open it again to see the newest version.")
        guide = new.guide.model_dump(mode="json")
        same = guide == Guide.model_validate(r.guide).model_dump(mode="json")
        name = (await the(conn, "SELECT name FROM members WHERE id = :m", m=me.member_id)).name
        await run(conn, """INSERT INTO recipe_versions (family_id, recipe_id, guide, reason, edited_by)
                           VALUES (:f, :r, CAST(:g AS jsonb), :w, :m)""", f=me.family_id, r=recipe_id, m=me.member_id,
                  g=json.dumps(guide | {"check": []}, ensure_ascii=False), w=f"{name} {'checked' if same else 'corrected'} it")


@router.delete("/api/recipes/{recipe_id}", status_code=204)
async def delete_recipe(recipe_id: UUID, me: SignedIn, db: Db) -> None:
    """Removes the recipe, its history, every video of it and every message about it."""
    async with db.family(me.family_id) as conn:
        r = await one(conn, "SELECT teacher_id FROM recipes WHERE id = :r FOR UPDATE", r=recipe_id)
        if r is None:
            raise HTTPException(404, GONE)
        if r.teacher_id != me.member_id:
            raise HTTPException(403, "Only the person who taught this recipe can delete it.")
        for c in await rows(conn, "SELECT id FROM recordings WHERE recipe_id = :r", r=recipe_id):
            await emit(conn, me.family_id, "remove", ref=c.id)
        for q in await rows(conn, f"SELECT id FROM requests WHERE recipe_id = :r AND state IN {OPEN}", r=recipe_id):
            await emit(conn, me.family_id, "reply", ref=q.id)
        await run(conn, "DELETE FROM recipes WHERE id = :r", r=recipe_id)


@router.post("/api/attempts/{recording_id}/ask", status_code=202)
async def ask_about_attempt(recording_id: UUID, ask: Ask, me: SignedIn, db: Db) -> None:
    """The learner picks which difference is worth asking about. The relative then sees both clips."""
    async with db.family(me.family_id) as conn:
        found = await one(conn, """SELECT c.differences, r.id AS recipe_id, r.teacher_id FROM recordings c
            JOIN recipes r ON r.id = c.recipe_id WHERE c.id = :c AND c.member_id = :m AND c.kind = 'attempt'
            FOR UPDATE OF c""", c=recording_id, m=me.member_id)
        noticed = found.differences or [] if found else []
        if not found or not 0 <= ask.difference < len(noticed):
            raise HTTPException(404, "That isn't one of the things I noticed.")
        chosen = noticed[ask.difference]
        if chosen.get("asked"):
            return
        if sum(bool(d.get("asked")) for d in noticed) >= MAX_ASKS:
            raise HTTPException(409, f"You can ask about {MAX_ASKS} things for each try.")
        chosen["asked"] = True
        await run(conn, "UPDATE recordings SET differences = CAST(:d AS jsonb) WHERE id = :c",
                  d=json.dumps(noticed, ensure_ascii=False), c=recording_id)
        desk = Desk(conn, me.family_id, await rows(conn, MEMBERS), Phrasebook.english())
        await Agent.ask_teacher(desk, found.recipe_id, found.teacher_id, me.member_id, chosen["question_for_teacher"],
                                attempt=recording_id, at=chosen.get("attempt_seconds"), lesson=chosen.get("lesson_seconds"))


# A lesson is private until its recipe is finished. A try is seen only by the person who made it,
# and by the relative once they are asked about it. A voice message is never shared.
ALLOWED = """SELECT c.id, c.kind FROM recordings c LEFT JOIN recipes r ON r.id = c.recipe_id
    WHERE c.id = :c AND c.state = 'ready' AND (
        c.member_id = :m
        OR (c.kind = 'lesson' AND r.published_at IS NOT NULL)
        OR (c.kind = 'attempt' AND r.teacher_id = :m
            AND EXISTS (SELECT 1 FROM questions q WHERE q.attempt_id = c.id AND q.sent_at IS NOT NULL)))"""


@router.get("/api/recordings/{recording_id}/{part}", response_class=FileResponse)
async def play(recording_id: UUID, part: Literal["file", "poster"], me: SignedIn, db: Db, request: Request) -> FileResponse:
    async with db.family(me.family_id) as conn:
        found = await one(conn, ALLOWED, c=recording_id, m=me.member_id)
    files = storage(request)
    if found:
        voice = found.kind == "voice"
        path = files.voice(me.family_id, recording_id) if voice else files.video(me.family_id, recording_id)
        kind = "audio/mp4" if voice else "video/mp4"
        if part == "poster":
            path, kind = files.poster(me.family_id, recording_id), "image/jpeg"
        if path.exists():
            return FileResponse(path, media_type=kind, headers={"Cache-Control": "private, max-age=3600"})
    raise HTTPException(404, "That recording isn't available.")
