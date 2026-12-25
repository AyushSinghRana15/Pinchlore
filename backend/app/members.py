"""Adding, removing and writing to the people in a family."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.ext.asyncio import AsyncConnection

from .db import rows, run, the
from .live import changed
from .outbox import emit
from .phrases import ENGLISH

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Language = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Person(BaseModel):
    name: Short
    relation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    language: Language = "English"


class Farewell(BaseModel):
    name: Short  # typed by hand, to be sure


async def agent_says(conn: AsyncConnection, family_id: UUID, member_id: UUID, body: str) -> None:
    await run(conn, "INSERT INTO messages (family_id, member_id, sender, body) VALUES (:f, :m, 'agent', :b)",
              f=family_id, m=member_id, b=body)
    await changed(conn, member_id)


async def add_member(conn: AsyncConnection, family_id: UUID, family: str, agent: str, p: Person, *, organiser: bool) -> UUID:
    member_id = uuid4()
    await run(conn, """INSERT INTO members (id, family_id, name, relation, language, organiser)
                       VALUES (:m, :f, :n, :r, :l, :o)""",
              m=member_id, f=family_id, n=p.name, r=p.relation, l=p.language, o=organiser)
    if p.language.lower() == "english":
        await agent_says(conn, family_id, member_id, ENGLISH["welcome"].format(name=p.name, agent=agent, family=family))
    else:  # the agent welcomes them in their own language
        await emit(conn, family_id, "message", member_id=member_id)
    return member_id


async def update_person(conn: AsyncConnection, member_id: UUID, p: Person) -> int:
    return await run(conn, "UPDATE members SET name = :n, relation = :r, language = :l WHERE id = :m",
                     n=p.name, r=p.relation, l=p.language, m=member_id)


async def remove_member(conn: AsyncConnection, family_id: UUID, member_id: UUID, goodbye: Farewell, wrong: str) -> None:
    """Removes a person, every recipe they taught, and all their messages and recordings."""
    name = (await the(conn, "SELECT name FROM members WHERE id = :m", m=member_id)).name
    if goodbye.name.lower() != name.lower():
        raise HTTPException(422, wrong)
    for c in await rows(conn, """SELECT id FROM recordings WHERE member_id = :m
                                 OR recipe_id IN (SELECT id FROM recipes WHERE teacher_id = :m)""", m=member_id):
        await emit(conn, family_id, "remove", ref=c.id)
    for q in await rows(conn, "SELECT id FROM requests WHERE teacher_id = :m AND closed_at IS NULL", m=member_id):
        await emit(conn, family_id, "reply", ref=q.id)
    await run(conn, "DELETE FROM members WHERE id = :m", m=member_id)
