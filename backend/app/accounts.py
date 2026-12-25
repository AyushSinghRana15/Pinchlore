"""Ways back in: a password, used with an email address or a user ID, or a Google account.

The email address is the unique key of a password login. The user ID is an optional second name for it.
Both ways are optional and belong to one member. Relatives who only use invite links never need them.
"""

import asyncio
import re
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from . import google
from .auth import Db, Me, SignedIn, current_member, hash_token, start_session
from .config import settings
from .db import one, rows, run, the
from .limits import address, limiter
from .members import agent_says

router = APIRouter()

QUARTER = 900.0
TRIES_PER_ADDRESS, TRIES_PER_PERSON = 30, 10  # every 15 minutes
FRESH = "15 minutes"  # how long after opening an invite, or using Google, a forgotten password can be replaced
SHORTEST = 10

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_nobody = _hasher.hash("nobody has this password")
_at_once = asyncio.Semaphore(4)  # checking a password is slow and uses memory on purpose

EMAIL_TAKEN = "That email address already has a login. Sign in with it, or use another one."
ID_TAKEN = "Someone already uses that user ID. Try adding a number or your family name."
Typed = Annotated[str, StringConstraints(max_length=200)]
WAIT = "Too many tries. Wait 15 minutes, or ask your family organiser for a new link."
WRONG = "Those sign-in details don't match. If you've forgotten the password, ask your family organiser for a new link."


class Credentials(BaseModel):
    who: Typed  # an email address or a user ID
    password: Typed


class NewLogin(BaseModel):
    email: Annotated[str, StringConstraints(max_length=300)]
    user_id: Typed = ""
    password: Typed


class NewPassword(NewLogin):
    current: Typed = ""


@dataclass(frozen=True)
class Checked:
    """A login that is ready to be saved."""

    email: str
    user_id: str | None
    secret: str


class SignInOptions(BaseModel):
    google: bool


class Account(BaseModel):
    email: str | None  # set when there is a password
    user_id: str | None
    google: str | None  # the linked Google account's address
    google_offered: bool
    needs_current: bool  # the old password must be typed to replace it
    devices: int


class GoTo(BaseModel):
    url: str


def name_lookup(email_or_id: str) -> str:
    # A user ID never contains "@", so it can't stand in for someone's email address.
    return hash_token(f"password:{email_or_id}")


def google_lookup(sub: str) -> str:
    return hash_token(f"google:{sub}")


# Capital letters never matter, because phones add them by themselves.
def clean_email(typed: str) -> str:
    email = typed.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "That doesn't look like an email address.")
    return email


def clean_id(typed: str) -> str | None:
    user_id = typed.strip().lower()
    if not user_id:
        return None
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,63}", user_id):
        raise HTTPException(422, "A user ID needs 3 to 64 letters or numbers, with no spaces. Dots, dashes and underscores are fine.")
    return user_id


def check_strength(password: str, *names: str) -> None:
    if len(password) < SHORTEST:
        raise HTTPException(422, f"Use at least {SHORTEST} characters. Three or four words together work well.")
    plain = password.lower()
    if len(set(plain)) < 5 or plain in names or plain.strip("0123456789!") in names:
        raise HTTPException(422, "That password is too easy to guess. Three or four words together work well.")


async def check(new: NewLogin) -> Checked:
    email, user_id = clean_email(new.email), clean_id(new.user_id)
    check_strength(new.password, email, email.split("@")[0], user_id or "")
    async with _at_once:
        return Checked(email, user_id, await asyncio.to_thread(_hasher.hash, new.password))


async def matches(password: str, hashed: str) -> bool:
    def check() -> bool:
        try:
            return _hasher.verify(hashed, password)
        except (VerificationError, InvalidHashError):
            return False

    async with _at_once:
        return await asyncio.to_thread(check)


@router.get("/api/sign-in")
async def sign_in_options() -> SignInOptions:
    return SignInOptions(google=google.ready(settings()))


@router.post("/api/sign-in", status_code=204)
async def sign_in(typed: Credentials, request: Request, response: Response, db: Db) -> None:
    lookup, limits = name_lookup(typed.who.strip().lower()), limiter(request)
    if not (limits.allow("sign-in from", address(request), TRIES_PER_ADDRESS, QUARTER)
            and limits.allow("sign-in as", lookup, TRIES_PER_PERSON, QUARTER)):
        raise HTTPException(429, WAIT)
    async with db.token(lookup) as conn:
        found = await one(conn, "SELECT family_id, member_id, secret FROM logins WHERE kind = 'password'")
    # An unknown name takes just as long, so the time doesn't reveal who has an account.
    right = await matches(typed.password, found.secret if found else _nobody)
    if not found or not right:
        raise HTTPException(401, WRONG)
    limits.forget("sign-in as", lookup)
    async with db.family(found.family_id) as conn:
        await start_session(conn, response, found.family_id, found.member_id, "password")


async def _fresh(conn: AsyncConnection, me: Me) -> bool:
    return bool(await one(conn, f"""SELECT 1 FROM sessions WHERE token_hash = :h AND opened_with IN ('invite', 'google')
        AND created_at > now() - interval '{FRESH}'""", h=me.token_hash))  # noqa: S608 - a constant


@router.get("/api/account")
async def get_account(me: SignedIn, db: Db) -> Account:
    async with db.family(me.family_id) as conn:
        ways = {w.kind: w for w in await rows(conn, "SELECT kind, email, user_id FROM logins WHERE member_id = :m", m=me.member_id)}
        devices = await the(conn, "SELECT count(*) AS n FROM sessions WHERE member_id = :m AND expires_at > now()", m=me.member_id)
        password, linked = ways.get("password"), ways.get("google")
        return Account(
            email=password.email if password else None, user_id=password.user_id if password else None,
            google=linked.email if linked else None, google_offered=google.ready(settings()),
            needs_current=password is not None and not await _fresh(conn, me), devices=devices.n,
        )


@router.post("/api/account/password", status_code=204)
async def set_password(new: NewPassword, me: SignedIn, request: Request, db: Db) -> None:
    """Adds a password, or replaces it and signs out this person's other devices."""
    ready = await check(new)
    if not limiter(request).allow("password of", str(me.member_id), TRIES_PER_PERSON, QUARTER):
        raise HTTPException(429, "Too many tries. Wait 15 minutes.")
    async with db.family(me.family_id) as conn:
        old = await one(conn, "SELECT secret FROM logins WHERE member_id = :m AND kind = 'password'", m=me.member_id)
        fresh = await _fresh(conn, me)
    if old and not fresh and not await matches(new.current, old.secret):
        raise HTTPException(403, "Your current password isn't right.")
    async with db.family(me.family_id) as conn:
        replaced = await run(conn, "DELETE FROM logins WHERE member_id = :m AND kind = 'password'", m=me.member_id)
        await save_password(conn, me.family_id, me.member_id, ready)
        if replaced:
            await run(conn, "DELETE FROM sessions WHERE member_id = :m AND token_hash <> :h", m=me.member_id, h=me.token_hash)
        await _tell(conn, me, "new password" if replaced else "password")


async def save_password(conn: AsyncConnection, family_id: UUID, member_id: UUID, ready: Checked) -> None:
    try:
        await run(conn, """INSERT INTO logins (lookup, also, family_id, member_id, kind, email, user_id, secret)
                           VALUES (:l, :a, :f, :m, 'password', :e, :u, :s)""",
                  l=name_lookup(ready.email), a=name_lookup(ready.user_id) if ready.user_id else None,
                  f=family_id, m=member_id, e=ready.email, u=ready.user_id, s=ready.secret)
    except IntegrityError as clash:
        which = getattr(getattr(clash.orig, "diag", None), "constraint_name", "")
        raise HTTPException(409, ID_TAKEN if which == "logins_also_key" else EMAIL_TAKEN) from None


async def _tell(conn: AsyncConnection, me: Me, what: str) -> None:
    await agent_says(conn, me.family_id, me.member_id,
                     f"A {what} can now be used to sign in as you. If that wasn't you, tell your family organiser.")


@router.delete("/api/account/{kind}", status_code=204)
async def remove_login(kind: Literal["password", "google"], me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM logins WHERE member_id = :m AND kind = :k", m=me.member_id, k=kind)


@router.post("/api/account/sign-out-others", status_code=204)
async def sign_out_others(me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM sessions WHERE member_id = :m AND token_hash <> :h", m=me.member_id, h=me.token_hash)


class Purpose(BaseModel):
    link: bool = False  # add Google to the person signed in here, instead of signing in with it


@router.post("/api/google")
async def google_start(purpose: Purpose, request: Request, response: Response, db: Db) -> GoTo:
    s = settings()
    if not google.ready(s):
        raise HTTPException(404, "Google sign-in isn't set up here.")
    if not limiter(request).allow("google from", address(request), TRIES_PER_ADDRESS, QUARTER):
        raise HTTPException(429, WAIT)
    me = await current_member(request, db) if purpose.link else None
    trip = google.Trip.new(link=me.token_hash if me else "")
    trip.pack(response, s)
    return GoTo(url=trip.address(s))


@router.get("/api/google/callback", include_in_schema=False)
async def google_back(request: Request, db: Db, state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    """Google sends the person back here. Problems become a short word that the page turns into a sentence."""
    s = settings()
    trip = google.Trip.unpack(request)
    linking = bool(trip and trip.link)

    def back(problem: str = "") -> RedirectResponse:
        to = f"/app?google={problem or 'added'}#account" if linking else f"/sign-in?google={problem}" if problem else "/app"
        reply = RedirectResponse(s.public_url + to, 303)
        google.Trip.clear(reply, s)
        return reply

    if trip is None or not trip.started_by(state):
        return back("expired")
    if error or not code:
        return back("cancelled")
    try:
        who = await google.who(s, trip, code)
    except google.GoogleProblem:
        return back("failed")
    if linking:
        try:
            me = await current_member(request, db)
            if me.token_hash != trip.link:  # someone else signed in here in the meantime
                return back("expired")
            async with db.family(me.family_id) as conn:
                await run(conn, "DELETE FROM logins WHERE member_id = :m AND kind = 'google'", m=me.member_id)
                await run(conn, """INSERT INTO logins (lookup, family_id, member_id, kind, email) VALUES (:l, :f, :m, 'google', :e)""",
                          l=google_lookup(who.sub), f=me.family_id, m=me.member_id, e=who.email)
                await _tell(conn, me, "Google account")
        except IntegrityError:
            return back("taken")
        except HTTPException:
            return back("expired")
        return back()
    async with db.token(google_lookup(who.sub)) as conn:
        found = await one(conn, "SELECT family_id, member_id FROM logins WHERE kind = 'google'")
    if found is None:
        return back("unknown")
    reply = back()
    async with db.family(UUID(str(found.family_id))) as conn:
        await start_session(conn, reply, found.family_id, found.member_id, "google")
    return reply
