"""Signing in with Google: the authorization code flow with PKCE, done entirely by the server.

Only the person's Google ID and email are requested. Nothing is loaded from Google on any page.
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import Request, Response

from .config import Settings, settings

MINUTES = 10
ISSUERS = ("https://accounts.google.com", "accounts.google.com")


class GoogleProblem(Exception):
    pass


@dataclass(frozen=True)
class GoogleUser:
    sub: str
    email: str


def ready(s: Settings) -> bool:
    return bool(s.google_client_id and s.google_client_secret.get_secret_value())


def callback(s: Settings) -> str:
    return f"{s.public_url}/api/google/callback"


def _cookie(s: Settings) -> str:
    return "__Host-google" if s.secure else "google"


@dataclass(frozen=True)
class Trip:
    """What this browser must bring back from Google, kept in a short-lived cookie that scripts can't read."""

    state: str
    nonce: str
    verifier: str
    link: str  # the session that Google is being added to, or empty when signing in

    @classmethod
    def new(cls, link: str) -> "Trip":
        return cls(secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48), link)

    def pack(self, response: Response, s: Settings) -> None:
        value = base64.urlsafe_b64encode(json.dumps(asdict(self)).encode()).decode()
        response.set_cookie(_cookie(s), value, max_age=MINUTES * 60, httponly=True, secure=s.secure, samesite="lax", path="/")

    @classmethod
    def unpack(cls, request: Request) -> "Trip | None":
        try:
            found = json.loads(base64.urlsafe_b64decode(request.cookies.get(_cookie(settings()), "")))
            return cls(**{k: str(found[k]) for k in ("state", "nonce", "verifier", "link")})
        except (ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def clear(response: Response, s: Settings) -> None:
        response.delete_cookie(_cookie(s), path="/", secure=s.secure, httponly=True, samesite="lax")

    def started_by(self, state: str) -> bool:
        return bool(self.state) and secrets.compare_digest(self.state.encode(), state.encode())

    def address(self, s: Settings) -> str:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        return s.google_authorize_url + "?" + urlencode({
            "client_id": s.google_client_id, "redirect_uri": callback(s), "response_type": "code", "scope": "openid email",
            "state": self.state, "nonce": self.nonce, "code_challenge": challenge, "code_challenge_method": "S256",
            "prompt": "select_account",
        })


async def who(s: Settings, trip: Trip, code: str) -> GoogleUser:
    """Swaps the one-time code for the person's identity."""
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            reply = await http.post(s.google_token_url, data={
                "client_id": s.google_client_id, "client_secret": s.google_client_secret.get_secret_value(),
                "code": code, "code_verifier": trip.verifier, "grant_type": "authorization_code", "redirect_uri": callback(s),
            })
        reply.raise_for_status()
        claims = _claims(reply.json()["id_token"])
        # The token came straight from Google over HTTPS, so OpenID Connect lets these checks replace the signature check.
        if (claims["iss"] in ISSUERS and claims["aud"] == s.google_client_id and float(claims["exp"]) > time.time()
                and secrets.compare_digest(str(claims["nonce"]).encode(), trip.nonce.encode()) and claims["sub"]):
            return GoogleUser(sub=str(claims["sub"]), email=str(claims["email"])[:254])
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        raise GoogleProblem from None
    raise GoogleProblem


def _claims(token: str) -> dict[str, Any]:
    body = token.split(".")[1]
    found: dict[str, Any] = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return found
