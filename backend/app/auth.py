"""Invites and sessions. Only hashes of tokens are stored."""

import hashlib
import secrets
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .config import settings
from .db import Database, use_family

SESSION_DAYS = 180
INVITE_DAYS = 7


def new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def cookie_name() -> str:
    # Browsers only accept the __Host- prefix on HTTPS, where it stops other subdomains setting it.
    return "__Host-session" if settings().secure else "session"


@dataclass(frozen=True)
class Me:
    family_id: UUID
    member_id: UUID
    organiser: bool
    token_hash: str


def database(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


Db = Annotated[Database, Depends(database)]


async def find_session(db: Database, token_hash: str) -> Me | None:
    async with db.token(token_hash) as conn:
        row = (await conn.execute(
            text("SELECT family_id, member_id FROM sessions WHERE token_hash = :h AND expires_at > now()"),
            {"h": token_hash},
        )).one_or_none()
        if row is None:
            return None
        await use_family(conn, row.family_id)
        organiser = (await conn.execute(
            text("SELECT organiser FROM members WHERE id = :m"), {"m": row.member_id}
        )).scalar_one()
        return Me(row.family_id, row.member_id, organiser, token_hash)


async def current_member(request: Request, db: Db) -> Me:
    token = request.cookies.get(cookie_name(), "")
    me = await find_session(db, hash_token(token)) if token else None
    if me is None:
        raise HTTPException(401, "Please sign in.")
    return me


SignedIn = Annotated[Me, Depends(current_member)]


async def organiser_only(me: SignedIn) -> Me:
    if not me.organiser:
        raise HTTPException(403, "Only the family organiser can do that.")
    return me


Organiser = Annotated[Me, Depends(organiser_only)]


async def start_session(conn: AsyncConnection, response: Response, family_id: UUID, member_id: UUID, how: str) -> None:
    token, token_hash = new_token()
    await conn.execute(
        text("""INSERT INTO sessions (token_hash, family_id, member_id, opened_with, expires_at)
                VALUES (:h, :f, :m, :how, now() + make_interval(days => :days))"""),
        {"h": token_hash, "f": family_id, "m": member_id, "how": how, "days": SESSION_DAYS},
    )
    response.set_cookie(
        cookie_name(), token, max_age=SESSION_DAYS * 86400,
        httponly=True, secure=settings().secure, samesite="lax", path="/",
    )


async def make_invite(conn: AsyncConnection, family_id: UUID, member_id: UUID) -> str:
    """A new link replaces any unused one for the same person."""
    token, token_hash = new_token()
    await conn.execute(text("DELETE FROM invites WHERE member_id = :m AND used_at IS NULL"), {"m": member_id})
    await conn.execute(
        text("""INSERT INTO invites (token_hash, family_id, member_id, expires_at)
                VALUES (:h, :f, :m, now() + make_interval(days => :days))"""),
        {"h": token_hash, "f": family_id, "m": member_id, "days": INVITE_DAYS},
    )
    # After "#", so the token never reaches server logs or link previews.
    return f"{settings().public_url}/join#{token}"
