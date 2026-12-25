"""The public side: recipes people chose to share, and what other families think of them.

Every family recipe starts private. Sharing makes a separate public copy with only the title, summary,
ingredients, steps and tips, under a name the cook picks. Chats, questions, history and family names never leave.
"""

import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncConnection

from .auth import Db, Me, SignedIn, cookie_name, find_session, hash_token
from .brain import Guide
from .db import one, rows, run, the
from .library import LATEST
from .limits import address, limiter
from .uploads import storage

router = APIRouter(prefix="/api/social")
PAGE = 24
DAY, HOUR = 86400.0, 3600.0
GONE = "That recipe isn't shared any more."

PublicName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Words = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Search = Annotated[str, StringConstraints(max_length=80)]


async def visitor(request: Request, db: Db) -> Me | None:
    """Anyone may look. Signing in adds what's saved and followed."""
    token = request.cookies.get(cookie_name(), "")
    return await find_session(db, hash_token(token)) if token else None


Visitor = Annotated[Me | None, Depends(visitor)]


class PostCard(BaseModel):
    id: UUID
    title: str
    summary: str
    cook_id: UUID
    cook: str
    picture: bool
    video: bool
    stars: float | None
    ratings: int
    saved: bool
    ours: bool  # from this visitor's own family
    shared_at: datetime


class Review(BaseModel):
    id: UUID
    cook: str
    stars: int
    body: str
    mine: bool
    created_at: datetime


class Post(PostCard):
    guide: Guide
    reviews: list[Review]
    my_stars: int | None
    following: bool
    mine: bool
    signed_in: bool


class Cook(BaseModel):
    id: UUID
    name: str
    dishes: int
    following: bool
    mine: bool


class Share(BaseModel):
    recipe_id: UUID
    name: PublicName
    picture: bool
    video: bool


class Rating(BaseModel):
    stars: Annotated[int, Field(ge=1, le=5)]
    body: Words = ""
    name: PublicName | None = None  # needed the first time


class Report(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    rating_id: UUID | None = None


class Myself(BaseModel):
    cook_id: UUID | None
    name: str | None
    new_ratings: int


CARD = """p.id, p.guide->>'title' AS title, p.guide->>'summary' AS summary, c.id AS cook_id, c.name AS cook,
    p.picture IS NOT NULL AS picture, p.video IS NOT NULL AS video, s.stars, s.ratings, p.created_at AS shared_at,
    EXISTS (SELECT 1 FROM saves v WHERE v.post_id = p.id) AS saved, p.family_id = CAST(:f AS uuid) IS TRUE AS ours"""
FROM = """FROM posts p JOIN cooks c ON c.id = p.cook_id
    CROSS JOIN LATERAL (SELECT avg(stars)::float AS stars, count(*) AS ratings FROM ratings r
                        WHERE r.post_id = p.id AND r.hidden_at IS NULL) s"""
# A single five-star rating shouldn't beat fifty good ones, so everyone starts with three middling ones.
ORDER = {"new": "p.created_at DESC", "top": "(coalesce(s.stars, 0) * s.ratings + 9) / (s.ratings + 3) DESC, p.created_at DESC"}


@router.get("")
async def feed(
    me: Visitor, db: Db, sort: Literal["new", "top"] = "new", show: Literal["all", "following", "saved"] = "all",
    search: Search = "", cook: UUID | None = None, page: Annotated[int, Field(ge=0, le=200)] = 0,
) -> list[PostCard]:
    async with db.anyone(me.family_id if me else None) as conn:
        found = await rows(conn, f"""SELECT {CARD} {FROM} WHERE p.hidden_at IS NULL
            AND (:q = '' OR concat_ws(' ', c.name, p.guide::text) ILIKE '%' || :q || '%')
            AND (CAST(:c AS uuid) IS NULL OR p.cook_id = :c)
            AND (:show <> 'saved' OR EXISTS (SELECT 1 FROM saves v WHERE v.post_id = p.id))
            AND (:show <> 'following' OR EXISTS (SELECT 1 FROM follows w WHERE w.cook_id = c.id AND w.member_id = :m))
            ORDER BY {ORDER[sort]} LIMIT {PAGE} OFFSET :skip""",
            q=search.strip().replace("%", "").replace("_", " "), c=cook, show=show, skip=page * PAGE,
            f=me.family_id if me else None, m=me.member_id if me else None)
        return [PostCard.model_validate(dict(r._mapping)) for r in found]


@router.get("/me")
async def about_me(me: SignedIn, db: Db) -> Myself:
    async with db.family(me.family_id) as conn:
        found = await one(conn, """SELECT c.id, c.name, (SELECT count(*) FROM ratings r JOIN posts p ON p.id = r.post_id
            WHERE p.cook_id = c.id AND r.created_at > c.seen_at AND r.hidden_at IS NULL) AS fresh
            FROM cooks c WHERE c.member_id = :m""", m=me.member_id)
        return Myself(cook_id=found.id, name=found.name, new_ratings=found.fresh) if found else Myself(
            cook_id=None, name=None, new_ratings=0)


@router.post("/seen", status_code=204)
async def seen(me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "UPDATE cooks SET seen_at = now() WHERE member_id = :m", m=me.member_id)


async def _cook(conn: AsyncConnection, me: Me, name: str | None) -> UUID:
    """This person's public identity, made the first time they choose a name."""
    known = await one(conn, "SELECT id FROM cooks WHERE member_id = :m", m=me.member_id)
    if known is None:
        if not name:
            raise HTTPException(422, "Choose the name other people will see first.")
        made = await the(conn, "INSERT INTO cooks (family_id, member_id, name) VALUES (:f, :m, :n) RETURNING id",
                         f=me.family_id, m=me.member_id, n=name)
        return UUID(str(made.id))
    if name:
        await run(conn, "UPDATE cooks SET name = :n WHERE id = :c", n=name, c=known.id)
    return UUID(str(known.id))


def _slow_down(request: Request, me: Me, what: str, most: int, seconds: float) -> None:
    if not limiter(request).allow(what, str(me.member_id), most, seconds):
        raise HTTPException(429, "That's a lot in a short time. Please try again later.")


@router.post("/share")
async def share(new: Share, me: SignedIn, db: Db, request: Request) -> UUID:
    """Makes a recipe public, or refreshes its public copy."""
    _slow_down(request, me, "share", 30, DAY)
    async with db.family(me.family_id) as conn:
        r = await one(conn, f"""SELECT r.teacher_id, v.id AS version, v.guide,
                (SELECT id FROM recordings x WHERE x.recipe_id = r.id AND x.kind = 'lesson' AND x.state = 'ready'
                 ORDER BY created_at DESC LIMIT 1) AS lesson
            FROM recipes r {LATEST} WHERE r.id = :r AND r.published_at IS NOT NULL FOR UPDATE OF r""", r=new.recipe_id)
        if r is None:
            raise HTTPException(404, "That recipe isn't here, or isn't finished yet.")
        if r.teacher_id != me.member_id:
            raise HTTPException(403, "Only the person who taught this recipe can share it.")
        if r.guide.get("check"):
            raise HTTPException(409, "Check the marked amounts first, so other people get them right.")
        cook = await _cook(conn, me, new.name)
        post = await the(conn, """
            INSERT INTO posts (family_id, cook_id, recipe_id, guide, version, picture, video)
            VALUES (:f, :c, :r, CAST(:g AS jsonb), :v, :picture, :video)
            ON CONFLICT (recipe_id) DO UPDATE SET guide = excluded.guide, version = excluded.version,
                picture = excluded.picture, video = excluded.video RETURNING id""",
            f=me.family_id, c=cook, r=new.recipe_id, v=r.version,
            g=json.dumps(Guide.model_validate(r.guide).model_dump(mode="json"), ensure_ascii=False),
            picture=r.lesson if new.picture else None, video=r.lesson if new.video else None)
        return UUID(str(post.id))


@router.delete("/share/{recipe_id}", status_code=204)
async def stop_sharing(recipe_id: UUID, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        post = await one(conn, """SELECT p.id, p.hidden_at, r.teacher_id FROM posts p JOIN recipes r ON r.id = p.recipe_id
                                  WHERE p.recipe_id = :r""", r=recipe_id)
        if post is None:
            return
        if post.teacher_id != me.member_id and not me.organiser:
            raise HTTPException(403, "Only the person who taught this recipe, or an organiser, can do that.")
        if post.hidden_at:  # taking it down and sharing it again would skip the check
            raise HTTPException(409, "People reported this, so it's hidden until it has been checked. Nobody else can see it.")
        await run(conn, "DELETE FROM posts WHERE id = :p", p=post.id)


@router.get("/cooks/{cook_id}")
async def get_cook(cook_id: UUID, me: Visitor, db: Db) -> Cook:
    async with db.anyone(me.family_id if me else None) as conn:
        c = await one(conn, """SELECT c.id, c.name, c.member_id = CAST(:m AS uuid) IS TRUE AS mine,
                (SELECT count(*) FROM posts p WHERE p.cook_id = c.id AND p.hidden_at IS NULL) AS dishes,
                EXISTS (SELECT 1 FROM follows w WHERE w.cook_id = c.id AND w.member_id = :m) AS following
            FROM cooks c WHERE c.id = :c""", c=cook_id, m=me.member_id if me else None)
        if c is None:
            raise HTTPException(404, "That cook isn't here any more.")
        return Cook.model_validate(dict(c._mapping))


@router.post("/cooks/{cook_id}/follow", status_code=204)
async def follow(cook_id: UUID, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        c = await one(conn, "SELECT member_id FROM cooks WHERE id = :c", c=cook_id)
        if c is None:
            raise HTTPException(404, "That cook isn't here any more.")
        if c.member_id == me.member_id:
            raise HTTPException(409, "That's you.")
        await run(conn, "INSERT INTO follows (family_id, member_id, cook_id) VALUES (:f, :m, :c) ON CONFLICT DO NOTHING",
                  f=me.family_id, m=me.member_id, c=cook_id)


@router.delete("/cooks/{cook_id}/follow", status_code=204)
async def unfollow(cook_id: UUID, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM follows WHERE member_id = :m AND cook_id = :c", m=me.member_id, c=cook_id)


async def _shown(conn: AsyncConnection, post_id: UUID) -> Any:
    post = await one(conn, "SELECT id, family_id, picture, video FROM posts WHERE id = :p AND hidden_at IS NULL", p=post_id)
    if post is None:
        raise HTTPException(404, GONE)
    return post


@router.get("/{post_id}")
async def get_post(post_id: UUID, me: Visitor, db: Db) -> Post:
    async with db.anyone(me.family_id if me else None) as conn:
        who = {"f": me.family_id if me else None, "m": me.member_id if me else None}
        p = await one(conn, f"""SELECT {CARD}, p.guide, c.member_id = CAST(:m AS uuid) IS TRUE AS mine,
                EXISTS (SELECT 1 FROM follows w WHERE w.cook_id = c.id AND w.member_id = :m) AS following
            {FROM} WHERE p.id = :p AND p.hidden_at IS NULL""", p=post_id, **who)
        if p is None:
            raise HTTPException(404, GONE)
        reviews = [Review.model_validate(dict(r._mapping)) for r in await rows(conn, """
            SELECT r.id, c.name AS cook, r.stars, r.body, r.created_at, c.member_id = CAST(:m AS uuid) IS TRUE AS mine
            FROM ratings r JOIN cooks c ON c.id = r.cook_id WHERE r.post_id = :p AND r.hidden_at IS NULL
            ORDER BY mine DESC, r.created_at DESC LIMIT 60""", p=post_id, m=who["m"])]
        return Post(**p._mapping, reviews=reviews, signed_in=me is not None,
                    my_stars=next((r.stars for r in reviews if r.mine), None))


@router.get("/{post_id}/{part}", response_class=FileResponse)
async def watch(post_id: UUID, part: Literal["picture", "video"], db: Db, request: Request) -> FileResponse:
    async with db.anyone(None) as conn:
        post = await _shown(conn, post_id)
    files, recording = storage(request), post.picture if part == "picture" else post.video
    if recording:
        path = files.poster(post.family_id, recording) if part == "picture" else files.video(post.family_id, recording)
        if path.exists():
            # Checked again each time, so it stops working soon after the cook stops sharing.
            return FileResponse(path, media_type="image/jpeg" if part == "picture" else "video/mp4",
                                headers={"Cache-Control": "private, max-age=300"})
    raise HTTPException(404, GONE)


@router.put("/{post_id}/rating", status_code=204)
async def rate(post_id: UUID, new: Rating, me: SignedIn, db: Db, request: Request) -> None:
    _slow_down(request, me, "rate", 40, HOUR)
    async with db.family(me.family_id) as conn:
        post = await _shown(conn, post_id)
        if post.family_id == me.family_id:
            raise HTTPException(403, "Ratings come from other families, so they mean something.")
        cook = await _cook(conn, me, new.name)
        await run(conn, """INSERT INTO ratings (post_id, family_id, cook_id, stars, body) VALUES (:p, :f, :c, :s, :b)
                           ON CONFLICT (post_id, cook_id)
                           DO UPDATE SET stars = excluded.stars, body = excluded.body, created_at = now()""",
                  p=post_id, f=me.family_id, c=cook, s=new.stars, b=new.body)


@router.delete("/{post_id}/rating", status_code=204)
async def unrate(post_id: UUID, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, """DELETE FROM ratings WHERE post_id = :p AND hidden_at IS NULL
                           AND cook_id = (SELECT id FROM cooks WHERE member_id = :m)""", p=post_id, m=me.member_id)


@router.post("/{post_id}/save", status_code=204)
async def save(post_id: UUID, me: SignedIn, db: Db) -> None:
    """Puts it on the whole family's shelf."""
    async with db.family(me.family_id) as conn:
        await _shown(conn, post_id)
        await run(conn, "INSERT INTO saves (family_id, post_id) VALUES (:f, :p) ON CONFLICT DO NOTHING", f=me.family_id, p=post_id)


@router.delete("/{post_id}/save", status_code=204)
async def unsave(post_id: UUID, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM saves WHERE post_id = :p", p=post_id)


@router.post("/{post_id}/report", status_code=204)
async def report(post_id: UUID, new: Report, me: SignedIn, db: Db, request: Request) -> None:
    _slow_down(request, me, "report", 20, DAY)
    if not limiter(request).allow("report from", address(request), 40, DAY):
        raise HTTPException(429, "That's a lot in a short time. Please try again later.")
    async with db.family(me.family_id) as conn:
        await _shown(conn, post_id)
        if new.rating_id and not await one(conn, "SELECT 1 FROM ratings WHERE id = :r AND post_id = :p", r=new.rating_id, p=post_id):
            raise HTTPException(404, "That comment is gone.")
        await run(conn, """INSERT INTO reports (family_id, post_id, rating_id, reason) VALUES (:f, :p, :r, :why)
                           ON CONFLICT DO NOTHING""", f=me.family_id, p=post_id, r=new.rating_id, why=new.reason)
