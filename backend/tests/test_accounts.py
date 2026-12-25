"""Signing in with a user ID or Google, and what organisers can and can't do."""

import base64
import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, parse_qsl, urlsplit
from uuid import uuid4

import pytest
from conftest import ORIGIN

GOOD = "warm cumin smells nice"


def sign_in(who, user_id, password=GOOD):
    return who.post("/api/sign-in", json={"who": user_id, "password": password}).status_code


def choose(who, user_id, password=GOOD, current=""):
    return who.post("/api/account/password", json={
        "email": f"{user_id.replace(' ', '')}@example.com", "user_id": user_id, "password": password, "current": current})


def mine(who):
    return who.get("/api/family").json()["me"]


def chat(who):
    return [m["body"] for m in who.get("/api/messages").json()]


def test_an_email_or_user_id_works_on_another_phone(family, browser, owner_db):
    _, add = family("Accounts")
    asha, me = add("Asha"), f"asha.{uuid4().hex[:8]}"
    assert choose(asha, me).status_code == 204
    phone = browser()
    assert sign_in(phone, f" {me.upper()} ") == 204, "capitals and spaces don't matter"
    assert mine(phone) == mine(asha)
    assert sign_in(browser(), f"{me}@Example.com") == 204
    assert asha.get("/api/account").json() | {"google_offered": False} == {
        "email": f"{me}@example.com", "user_id": me, "google": None, "google_offered": False, "needs_current": False, "devices": 3}
    assert "can now be used to sign in as you" in chat(asha)[-1]
    kept = owner_db.execute("SELECT secret FROM logins WHERE user_id = %s", [me]).fetchone()[0]
    assert kept.startswith("$argon2id$") and GOOD not in kept


def test_wrong_and_unknown_look_the_same_and_guessing_is_stopped(family, browser):
    ravi, _ = family("Guess")
    me = f"ravi.{uuid4().hex[:8]}"
    choose(ravi, me)
    thief = browser()
    wrong = thief.post("/api/sign-in", json={"who": me, "password": "not it at all"})
    unknown = thief.post("/api/sign-in", json={"who": f"nobody.{uuid4().hex}", "password": GOOD})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json()) == (401, wrong.json())
    codes = [sign_in(thief, me, f"guess number {n}") for n in range(10)]
    assert codes[-1] == 429
    assert sign_in(thief, me) == 429, "even the right one waits"


@pytest.mark.parametrize(("user_id", "password", "says"), [
    ("ab", GOOD, "3 to 64"), ("two words", GOOD, "3 to 64"), ("fine.name", "short", "at least 10"),
    ("fine.name", "aaaaaaaaaaaaaa", "too easy"), ("grandmother", "Grandmother1", "too easy"),
])
def test_poor_choices_are_refused(family, user_id, password, says):
    ravi, _ = family("Picky")
    r = choose(ravi, user_id, password)
    assert r.status_code == 422 and says in r.json()["detail"]


def test_an_email_and_a_user_id_belong_to_one_person(family, browser):
    one, _ = family("First")
    two, _ = family("Second")
    me = f"singh.{uuid4().hex[:8]}"
    assert choose(one, me).status_code == 204

    def begin(email, user_id=""):
        who = browser()
        r = who.post("/api/families", json={
            "family_name": "Late", "you": {"name": "X"}, "login": {"email": email, "user_id": user_id, "password": GOOD}})
        return r.status_code, r.json()["detail"] if r.status_code >= 400 else who.get("/api/family").status_code

    status, says = begin(f"{me}@EXAMPLE.com")
    assert status == 409 and "email address already" in says
    status, says = begin(f"other-{me}@example.com", me.upper())
    assert status == 409 and "user ID" in says
    assert begin(f"other-{me}@example.com") == (201, 200), "a user ID is optional"
    assert sign_in(browser(), f"other-{me}@example.com") == 204
    taken = two.post("/api/account/password", json={"email": f"{me}@example.com", "password": GOOD})
    assert taken.status_code == 409
    assert two.get("/api/account").json()["email"] is None
    fake = two.post("/api/account/password", json={"email": "two@example.com", "user_id": f"{me}@example.com", "password": GOOD})
    assert fake.status_code == 422, "a user ID can't look like someone's email"


def test_changing_a_password_needs_the_old_one_and_signs_out_other_devices(family, browser, owner_db):
    ravi, _ = family("Change")
    me = f"ravi.{uuid4().hex[:8]}"
    choose(ravi, me)
    old_phone = browser()
    assert sign_in(old_phone, me) == 204
    assert ravi.get("/api/account").json()["needs_current"] is True
    assert choose(ravi, me, "a different long one").status_code == 403
    assert choose(ravi, me, "a different long one", GOOD).status_code == 204
    assert old_phone.get("/api/family").status_code == 401
    assert ravi.get("/api/family").status_code == 200
    assert sign_in(browser(), me) == 401
    assert sign_in(browser(), me, "a different long one") == 204


def test_a_new_link_rescues_a_forgotten_password(family, browser, owner_db):
    ravi, add = family("Forgot")
    asha, me = add("Asha"), f"asha.{uuid4().hex[:8]}"
    choose(asha, me)
    link = ravi.post(f"/api/members/{mine(asha)}/invite", json={}).json()["link"]
    phone = browser()
    phone.post("/api/invites/accept", json={"token": link.split("#")[1]})
    assert choose(phone, me, "remembered this time").status_code == 204
    owner_db.execute("UPDATE sessions SET created_at = now() - interval '1 hour' WHERE member_id = %s", [mine(phone)])
    assert choose(phone, me, "somebody else's choice").status_code == 403, "only straight after opening the link"


class FakeGoogle:
    def __init__(self) -> None:
        self.codes: dict[str, dict] = {}
        self.spoil: dict = {}
        outer = self

        class Token(BaseHTTPRequestHandler):
            def do_POST(self):
                sent = dict(parse_qsl(self.rfile.read(int(self.headers["content-length"])).decode()))
                known = outer.codes.pop(sent["code"], None)
                challenge = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
                right = known and known["challenge"] == challenge and sent["client_secret"] == "made-up"
                self.send_response(200 if right else 400)
                self.end_headers()
                if right:
                    body = base64.urlsafe_b64encode(json.dumps(known["claims"] | outer.spoil).encode()).rstrip(b"=").decode()
                    self.wfile.write(json.dumps({"id_token": f"e30.{body}.x"}).encode())

            def log_message(self, *_):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Token)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def visit(self, who, sub, link=False):
        """The whole trip: start here, choose an account at Google, and come back."""
        begun = who.post("/api/google", json={"link": link})
        assert begun.status_code == 200, begun.text
        asked = {k: v[0] for k, v in parse_qs(urlsplit(begun.json()["url"]).query).items()}
        code = uuid4().hex
        self.codes[code] = {"challenge": asked["code_challenge"], "claims": {
            "iss": "https://accounts.google.com", "aud": asked["client_id"], "exp": time.time() + 60,
            "nonce": asked["nonce"], "sub": sub, "email": f"{sub}@example.com"}}
        return asked["state"], code

    def back(self, who, state, code):
        r = who.get("/api/google/callback", params={"state": state, "code": code})
        assert r.status_code == 303
        return r.headers["location"].removeprefix(ORIGIN)


@pytest.fixture
def google(server):
    from app.config import settings

    fake, s = FakeGoogle(), settings()
    from pydantic import SecretStr
    s.google_client_id, s.google_client_secret = "pinchlore-test", SecretStr("made-up")
    s.google_token_url = f"http://127.0.0.1:{fake.http.server_port}/"
    yield fake
    s.google_client_id = ""
    fake.http.shutdown()


def test_google_is_offered_only_when_set_up(browser):
    assert browser().get("/api/sign-in").json() == {"google": False}
    assert browser().post("/api/google", json={}).status_code == 404


def test_google_is_added_once_and_then_signs_in(family, browser, google):
    ravi, add = family("Google")
    asha, sub, phone = add("Asha"), uuid4().hex, browser()
    assert google.back(phone, *google.visit(phone, sub)) == "/sign-in?google=unknown"
    assert google.back(asha, *google.visit(asha, sub, link=True)) == "/app?google=added#account"
    assert asha.get("/api/account").json()["google"] == f"{sub}@example.com"
    assert google.back(phone, *google.visit(phone, sub)) == "/app"
    assert mine(phone) == mine(asha)
    assert google.back(ravi, *google.visit(ravi, sub, link=True)) == "/app?google=taken#account"
    assert asha.delete("/api/account/google").status_code == 204
    phone = browser()
    assert google.back(phone, *google.visit(phone, sub)) == "/sign-in?google=unknown"


def test_google_replies_that_were_not_asked_for_are_refused(family, browser, google):
    ravi, _ = family("Forged")
    sub = uuid4().hex
    google.back(ravi, *google.visit(ravi, sub, link=True))
    victim = browser()
    state, code = google.visit(browser(), sub)  # begun in the attacker's browser
    assert google.back(victim, state, code) == "/sign-in?google=expired"
    state, code = google.visit(victim, sub)
    assert google.back(victim, "another-state", code) == "/sign-in?google=expired"
    state, code = google.visit(victim, sub)
    assert google.back(victim, state, "made-up-code") == "/sign-in?google=failed"
    for wrong in ({"nonce": "x"}, {"aud": "another-app"}, {"iss": "https://evil.test"}, {"exp": 1}):
        google.spoil = wrong
        assert google.back(victim, *google.visit(victim, sub)) == "/sign-in?google=failed", wrong
    google.spoil = {}
    assert victim.get("/api/family").status_code == 401
    assert browser().post("/api/google", json={"link": True}).status_code == 401


def test_only_organisers_manage_and_only_their_own_family(family):
    ravi, add = family("Manage")
    asha, (other, _) = add("Asha"), family("Elsewhere")
    who, stranger = mine(asha), mine(other)
    for path in ("family", f"members/{who}", f"members/{who}/organiser", "step-down", f"members/{who}/lock", f"members/{who}/remove"):
        assert asha.post(f"/api/admin/{path}", json={}).status_code == 403, path
    assert asha.get("/api/admin").status_code == 403
    person = {"name": "Changed", "relation": "", "language": "English"}
    for path, body in ((f"members/{stranger}", person), (f"members/{stranger}/organiser", {}),
                       (f"members/{stranger}/lock", {}), (f"members/{stranger}/remove", {"name": "Ravi"})):
        assert ravi.post(f"/api/admin/{path}", json=body).status_code == 404, path
    assert other.get("/api/family").json()["members"][0]["name"] == "Ravi"


def test_the_overview_counts_without_revealing(family, owner_db):
    ravi, add = family("Counts")
    asha = add("Asha")
    ravi.post("/api/members", json={"name": "Meena"})
    asha.post("/api/messages", json={"body": "a private thought", "client_id": str(uuid4())})
    owner_db.execute("""WITH r AS (INSERT INTO recipes (family_id, teacher_id, dish)
        SELECT family_id, id, 'surprise cake' FROM members WHERE id = %s RETURNING *)
        INSERT INTO requests (family_id, recipe_id, teacher_id, kind) SELECT family_id, id, teacher_id, 'recipe' FROM r""",
        [mine(asha)])
    owner_db.execute("""INSERT INTO ai_calls (family_id, kind, model, outcome, cost_usd)
        SELECT family_id, 'route', 'm', 'ok', 0.02 FROM members WHERE id = %s""", [mine(asha)])
    reply = ravi.get("/api/admin")
    seen = {m["name"]: m for m in reply.json()["members"]}
    assert "private thought" not in reply.text and "surprise" not in reply.text
    assert (seen["Asha"]["waiting"], seen["Asha"]["devices"], seen["Meena"]["devices"]) == (1, 1, 0)
    assert seen["Meena"]["link_until"] and not seen["Asha"]["link_until"]
    assert reply.json()["spent"] == pytest.approx(0.02)
    assert len(reply.json()["days"]) == 14 and reply.json()["days"][-1]["usd"] == pytest.approx(0.02)


def test_settings_and_people_can_be_corrected(family):
    ravi, add = family("Sing")
    asha = add("Aasha")
    assert ravi.post("/api/admin/family", json={"name": "Singh", "agent_name": "Chotu"}).status_code == 204
    ravi.post(f"/api/admin/members/{mine(asha)}", json={"name": "Asha", "relation": "Grandmother", "language": "Hindi"})
    asha.post("/api/me", json={"person": {"name": "Asha", "relation": "Dadi", "language": "Hindi"}})
    now = asha.get("/api/family").json()
    assert (now["name"], now["agent_name"]) == ("Singh", "Chotu")
    assert [(m["name"], m["relation"]) for m in now["members"]][1] == ("Asha", "Dadi")


def test_taking_access_away_keeps_recipes_and_a_new_link_lets_them_back(family, browser):
    ravi, add = family("Locked")
    asha, me = add("Asha"), f"asha.{uuid4().hex[:8]}"
    who = mine(asha)
    choose(asha, me)
    unused = ravi.post(f"/api/members/{who}/invite", json={}).json()["link"].split("#")[1]
    assert ravi.post(f"/api/admin/members/{who}/lock").status_code == 204
    assert asha.get("/api/family").status_code == 401
    assert sign_in(browser(), me) == 401
    assert browser().post("/api/invites/accept", json={"token": unused}).status_code == 404
    back = ravi.post(f"/api/members/{who}/invite", json={}).json()["link"].split("#")[1]
    assert asha.post("/api/invites/accept", json={"token": back}).status_code == 204


def test_a_family_always_has_an_organiser(family):
    ravi, add = family("Handover")
    asha, meena = add("Asha"), add("Meena")
    assert ravi.post("/api/admin/step-down").status_code == 409
    assert ravi.post(f"/api/admin/members/{mine(asha)}/organiser").status_code == 204
    assert "made you an organiser" in chat(asha)[-1]
    assert ravi.post(f"/api/admin/members/{mine(asha)}/remove", json={"name": "Asha"}).status_code == 409
    assert ravi.post(f"/api/admin/members/{mine(ravi)}/lock").status_code == 409
    assert ravi.post("/api/admin/step-down").status_code == 204
    assert ravi.get("/api/admin").status_code == 403
    assert asha.post("/api/admin/step-down").status_code == 409
    who = mine(meena)
    assert asha.post(f"/api/admin/members/{who}/remove", json={"name": "wrong"}).status_code == 422
    assert asha.post(f"/api/admin/members/{who}/remove", json={"name": "meena"}).status_code == 204
    assert meena.get("/api/family").status_code == 401
    assert ravi.post("/api/me/delete", json={"name": "Ravi"}).status_code == 204
