"""What a family's organisers can see and do.

They look after people and settings. They never see anyone's chat, unfinished recipes or private tries,
so this only counts such things and never names the dish.
"""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .auth import Db, Organiser
from .config import settings
from .db import one, rows, run, the
from .live import changed
from .members import Farewell, Person, Short, agent_says, remove_member, update_person

router = APIRouter(prefix="/api/admin")
NOT_HERE = "That person isn't in your family."


class Managed(Person):
    id: UUID
    organiser: bool
    devices: int
    ways: list[Literal["password", "google"]]
    link_until: datetime | None  # an invite link that hasn't been used yet
    recipes: int
    waiting: int  # how many things the agent is waiting for from them


class Day(BaseModel):
    day: date
    usd: float


class Overview(BaseModel):
    members: list[Managed]
    recipes: int
    recordings: int
    bytes: int
    waiting: int
    days: list[Day]  # the last 14, oldest first
    spent: float  # in the last 24 hours, which is what the limit counts
    limit: float
    started: datetime


class FamilySettings(BaseModel):
    name: Short
    agent_name: Short


@router.get("")
async def overview(me: Organiser, db: Db) -> Overview:
    async with db.family(me.family_id) as conn:
        members = await rows(conn, """
            SELECT m.id, m.name, m.relation, m.language, m.organiser,
                (SELECT count(*) FROM sessions s WHERE s.member_id = m.id AND s.expires_at > now()) AS devices,
                ARRAY(SELECT kind FROM logins l WHERE l.member_id = m.id ORDER BY kind) AS ways,
                (SELECT max(expires_at) FROM invites i WHERE i.member_id = m.id AND used_at IS NULL
                    AND expires_at > now()) AS link_until,
                (SELECT count(*) FROM recipes r WHERE r.teacher_id = m.id AND r.published_at IS NOT NULL) AS recipes,
                (SELECT count(*) FROM requests q WHERE q.teacher_id = m.id AND q.closed_at IS NULL) AS waiting
            FROM members m ORDER BY m.created_at, m.id""")
        kept = await the(conn, """SELECT count(*) AS n, coalesce(sum(received), 0)::bigint AS bytes FROM recordings
                                  WHERE state = 'ready'""")
        days = await rows(conn, """
            SELECT d::date AS day, coalesce(sum(a.cost_usd), 0)::float AS usd
            FROM generate_series(date_trunc('day', now()) - interval '13 days', date_trunc('day', now()), interval '1 day') d
            LEFT JOIN ai_calls a ON a.created_at >= d AND a.created_at < d + interval '1 day' GROUP BY d ORDER BY d""")
        spent = await the(conn, """SELECT coalesce(sum(cost_usd), 0)::float AS usd FROM ai_calls
                                   WHERE created_at > now() - interval '1 day'""")
        family = await the(conn, "SELECT created_at FROM families")
        return Overview(
            members=[Managed.model_validate(dict(m._mapping)) for m in members],
            recipes=sum(m.recipes for m in members), waiting=sum(m.waiting for m in members),
            recordings=kept.n, bytes=kept.bytes, days=[Day(day=d.day, usd=d.usd) for d in days],
            spent=spent.usd, limit=settings().daily_budget_usd, started=family.created_at,
        )


@router.post("/family", status_code=204)
async def update_family(new: FamilySettings, me: Organiser, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "UPDATE families SET name = :n, agent_name = :a", n=new.name, a=new.agent_name)
        for m in await rows(conn, "SELECT id FROM members"):
            await changed(conn, m.id)


@router.post("/members/{member_id}", status_code=204)
async def update_member(member_id: UUID, new: Person, me: Organiser, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        if not await update_person(conn, member_id, new):
            raise HTTPException(404, NOT_HERE)
        await changed(conn, member_id)


@router.post("/members/{member_id}/organiser", status_code=204)
async def make_organiser(member_id: UUID, me: Organiser, db: Db) -> None:
    """A second organiser can let the first one back in, so neither can be locked out for good."""
    async with db.family(me.family_id) as conn:
        if not await one(conn, "SELECT 1 FROM members WHERE id = :m", m=member_id):
            raise HTTPException(404, NOT_HERE)
        if await run(conn, "UPDATE members SET organiser = true WHERE id = :m AND NOT organiser", m=member_id):
            name = (await the(conn, "SELECT name FROM members WHERE id = :m", m=me.member_id)).name
            await agent_says(conn, me.family_id, member_id,
                             f"{name} made you an organiser. You can now invite people and look after the family's space.")


@router.post("/step-down", status_code=204)
async def step_down(me: Organiser, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await one(conn, "SELECT id FROM families FOR UPDATE")  # two organisers can't both leave at the same moment
        if not await one(conn, "SELECT 1 FROM members WHERE organiser AND id <> :m LIMIT 1", m=me.member_id):
            raise HTTPException(409, "Make someone else an organiser first, so the family always has one.")
        await run(conn, "UPDATE members SET organiser = false WHERE id = :m", m=me.member_id)


async def _other(conn, member_id: UUID, me: UUID) -> None:  # type: ignore[no-untyped-def]
    found = await one(conn, "SELECT organiser FROM members WHERE id = :m", m=member_id)
    if found is None:
        raise HTTPException(404, NOT_HERE)
    if member_id == me:
        raise HTTPException(409, "You can't do that to yourself here. Use your own account settings.")
    if found.organiser:
        raise HTTPException(409, "Organisers can't remove each other. They need to step down first.")


@router.post("/members/{member_id}/lock", status_code=204)
async def take_access_away(member_id: UUID, me: Organiser, db: Db) -> None:
    """Signs them out everywhere and cancels every way back in. Their recipes stay. A new link lets them return."""
    async with db.family(me.family_id) as conn:
        await _other(conn, member_id, me.member_id)
        await run(conn, "DELETE FROM sessions WHERE member_id = :m", m=member_id)
        await run(conn, "DELETE FROM logins WHERE member_id = :m", m=member_id)
        await run(conn, "DELETE FROM invites WHERE member_id = :m AND used_at IS NULL", m=member_id)
        await run(conn, "DELETE FROM push_subscriptions WHERE member_id = :m", m=member_id)


@router.post("/members/{member_id}/remove", status_code=204)
async def remove(member_id: UUID, goodbye: Farewell, me: Organiser, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await _other(conn, member_id, me.member_id)
        await remove_member(conn, me.family_id, member_id, goodbye, "That isn't their name.")
