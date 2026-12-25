import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4


def say(who, body, client_id=None):
    return who.post("/api/messages", json={"body": body, "client_id": str(client_id or uuid4())})


def chat(who):
    return [m["body"] for m in who.get("/api/messages").json()]


def test_family_chat_is_private_to_each_person(family):
    ravi, add = family("Singh")
    asha = add("Asha")
    assert "AI helper for the Singh family" in chat(asha)[0]
    assert say(ravi, "I'd like the dal recipe").status_code == 202
    assert chat(ravi)[-1] == "I'd like the dal recipe"
    assert len(chat(asha)) == 1
    got = asha.get("/api/family").json()
    assert [(m["name"], m["organiser"], m["joined"]) for m in got["members"]] == [("Ravi", True, True), ("Asha", False, True)]


def test_families_never_mix(family):
    one, _ = family("One")
    two, add = family("Two")
    say(one, "secret of one")
    assert "secret of one" not in chat(two)
    assert len(two.get("/api/family").json()["members"]) == 1
    outsider = one.get("/api/family").json()["me"]
    assert two.post(f"/api/members/{outsider}/invite", json={}).status_code == 404


def test_sign_in_is_required(browser):
    stranger = browser()
    for path in ("/api/family", "/api/messages", "/api/events"):
        assert stranger.get(path).status_code == 401
    stranger.cookies.set("session", "made-up")
    assert stranger.get("/api/family").status_code == 401


def test_invites_work_once(family, browser):
    ravi, _ = family("Once")
    link = ravi.post("/api/members", json={"name": "Asha"}).json()["link"]
    assert link.startswith("http://pinchlore.test/join#")
    token = {"token": link.split("#")[1]}
    assert browser().post("/api/invites/preview", json=token).json() == {"family_name": "Once", "name": "Asha"}
    devices = [browser() for _ in range(6)]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda b: b.post("/api/invites/accept", json=token).status_code, devices))
    assert sorted(codes) == [204, 404, 404, 404, 404, 404]
    assert browser().post("/api/invites/preview", json=token).status_code == 404


def test_expired_invites_and_sessions_are_refused(family, browser, owner_db):
    ravi, add = family("Late")
    asha = add("Asha")
    link = ravi.post("/api/members", json={"name": "Meena"}).json()["link"]
    owner_db.execute("""UPDATE invites SET expires_at = now() - interval '1 second'
        WHERE family_id = (SELECT id FROM families WHERE name = 'Late')""")
    assert browser().post("/api/invites/accept", json={"token": link.split("#")[1]}).status_code == 404
    owner_db.execute("""UPDATE sessions SET expires_at = now() - interval '1 second'
        WHERE family_id = (SELECT id FROM families WHERE name = 'Late')""")
    assert asha.get("/api/family").status_code == 401


def test_only_the_organiser_can_invite_and_a_lost_phone_is_signed_out(family):
    ravi, add = family("Lost")
    asha = add("Asha")
    member = asha.get("/api/family").json()["me"]
    assert asha.post("/api/members", json={"name": "X"}).status_code == 403
    assert asha.post(f"/api/members/{member}/invite", json={}).status_code == 403
    old = ravi.post(f"/api/members/{member}/invite", json={}).json()["link"]
    assert "new sign-in link" in chat(asha)[-1]
    new = ravi.post(f"/api/members/{member}/invite", json={"sign_out_devices": True}).json()["link"]
    assert asha.get("/api/family").status_code == 401
    assert asha.post("/api/invites/accept", json={"token": old.split("#")[1]}).status_code == 404
    assert asha.post("/api/invites/accept", json={"token": new.split("#")[1]}).status_code == 204
    assert asha.post("/api/sign-out").status_code == 204
    assert asha.get("/api/family").status_code == 401


def test_retries_and_bad_input(family):
    ravi, _ = family("Retry")
    same = uuid4()
    for _ in range(3):
        assert say(ravi, "once", same).status_code == 202
    assert chat(ravi).count("once") == 1
    assert say(ravi, "   ").status_code == 422
    assert say(ravi, "x" * 4001).status_code == 422


def test_other_sites_cannot_act_for_you(family):
    ravi, _ = family("Origin")
    r = ravi.post("/api/messages", json={"body": "hi", "client_id": str(uuid4())}, headers={"origin": "https://evil.test"})
    assert r.status_code == 403
    assert "hi" not in chat(ravi)


def test_screens_update_live_and_close_on_sign_out(family):
    ravi, add = family("Live")
    asha = add("Asha")
    member = asha.get("/api/family").json()["me"]
    seen, ready, finished = [], threading.Event(), threading.Event()

    def listen():
        with asha.stream("GET", "/api/events") as r:
            for line in r.iter_lines():
                if line.startswith("data:"):
                    seen.append(line)
                    ready.set()
        finished.set()

    threading.Thread(target=listen, daemon=True).start()
    assert ready.wait(5)
    ravi.post(f"/api/members/{member}/invite", json={"sign_out_devices": True})
    assert finished.wait(5), "the stream ends once the session is gone"
    assert "data: changed" in seen
