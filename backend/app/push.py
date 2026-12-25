"""Notifications on people's phones. They never contain what was said: a locked screen isn't private."""

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import UUID

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter
from py_vapid import Vapid, b64urlencode
from pydantic import AfterValidator, BaseModel, StringConstraints
from pywebpush import WebPushException, webpush
from temporalio import activity

from .auth import Db, SignedIn
from .config import Settings
from .db import Database, one, rows, run
from .phrases import Phrasebook

log = logging.getLogger(__name__)
router = APIRouter()
CONTACT = "https://github.com/AyushSinghRana15/Pinchlore"
# This server sends requests to these addresses, so only real push services are accepted.
SERVICES = ("fcm.googleapis.com", "updates.push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")


def known_service(endpoint: str) -> str:
    parts = urlsplit(endpoint)
    host = parts.hostname or ""
    known = any(host.endswith(s) if s.startswith(".") else host == s for s in SERVICES)
    if parts.scheme != "https" or not known or parts.port not in (None, 443) or parts.username:
        raise ValueError("Unknown notification service")
    return endpoint


Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-=]{10,200}$")]


class Subscription(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=1000), AfterValidator(known_service)]
    p256dh: Key
    auth: Key


class Unsubscribe(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=1000)]


@dataclass(frozen=True)
class PushRef:
    family_id: str
    member_id: str


def signer(s: Settings) -> Vapid | None:
    pem = s.vapid_private_key.get_secret_value()
    return Vapid.from_pem(pem.encode()) if pem else None


def public_key(s: Settings) -> str | None:
    key = signer(s)
    return b64urlencode(key.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)) if key else None


@router.post("/api/notifications", status_code=204)
async def subscribe(new: Subscription, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM push_subscriptions WHERE endpoint = :e", e=new.endpoint)
        await run(conn, """INSERT INTO push_subscriptions (endpoint, family_id, member_id, p256dh, auth) VALUES (:e, :f, :m, :p, :a)
                           ON CONFLICT (endpoint) DO NOTHING""",
                  e=new.endpoint, f=me.family_id, m=me.member_id, p=new.p256dh, a=new.auth)


@router.post("/api/notifications/off", status_code=204)
async def unsubscribe(old: Unsubscribe, me: SignedIn, db: Db) -> None:
    async with db.family(me.family_id) as conn:
        await run(conn, "DELETE FROM push_subscriptions WHERE endpoint = :e AND member_id = :m", e=old.endpoint, m=me.member_id)


class Notifier:
    def __init__(self, db: Database, book: Phrasebook, s: Settings) -> None:
        self.db, self.book, self.key = db, book, signer(s)

    @activity.defn
    async def notify(self, ref: PushRef) -> None:
        if self.key is None:
            return
        async with self.db.family(UUID(ref.family_id)) as conn:
            who = await one(conn, "SELECT m.language, f.agent_name FROM members m, families f WHERE m.id = :m", m=UUID(ref.member_id))
            phones = await rows(conn, "SELECT endpoint, p256dh, auth FROM push_subscriptions WHERE member_id = :m",
                                m=UUID(ref.member_id))
        if who is None or not phones:
            return
        text = json.dumps({"title": who.agent_name, "body": self.book.say(who.language, "notify")}, ensure_ascii=False)
        sent = await asyncio.gather(*(self._send(p, text) for p in phones))
        gone = [p.endpoint for p, ok in zip(phones, sent, strict=True) if not ok]
        async with self.db.family(UUID(ref.family_id)) as conn:
            for endpoint in gone:
                await run(conn, "DELETE FROM push_subscriptions WHERE endpoint = :e", e=endpoint)

    async def _send(self, phone: Any, text: str) -> bool:
        """Returns False when that phone no longer wants notifications."""
        try:
            await asyncio.to_thread(
                webpush, {"endpoint": phone.endpoint, "keys": {"p256dh": phone.p256dh, "auth": phone.auth}}, text,
                vapid_private_key=self.key, vapid_claims={"sub": CONTACT}, ttl=86400, timeout=15)
        except WebPushException as error:
            if error.response is not None and error.response.status_code in (404, 410):
                return False
            log.warning("A notification could not be sent")
        return True
