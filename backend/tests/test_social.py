"""Sharing a recipe with everyone, and what other families can do with it."""

import json
from uuid import UUID, uuid4

import pytest

from app import moderate

GUIDE = {"title": "Asha's dal", "summary": "Slow and smoky", "ingredients": [{"name": "Toor dal", "amount": "1 cup"}], "tools": [],
         "steps": [{"text": "Boil", "done_when": "soft", "video_seconds": 3}], "tips": [], "not_known": []}


def mine(who):
    return who.get("/api/family").json()["me"]


@pytest.fixture
def recipe(owner_db, pg):
    """A finished recipe with a video, put straight into the database."""

    def make(who, title="Asha's dal", check=()):
        member = mine(who)
        guide = GUIDE | {"title": title, "check": list(check)}
        r, family = owner_db.execute("""INSERT INTO recipes (family_id, teacher_id, dish, published_at)
            SELECT family_id, id, %s, now() FROM members WHERE id = %s RETURNING id, family_id""", [title, member]).fetchone()
        owner_db.execute("INSERT INTO recipe_versions (family_id, recipe_id, guide, reason) VALUES (%s, %s, %s, 'taught')",
                         [family, r, json.dumps(guide)])
        clip = owner_db.execute("""INSERT INTO recordings (family_id, member_id, recipe_id, kind, state, size, received)
            VALUES (%s, %s, %s, 'lesson', 'ready', 1, 1) RETURNING id""", [family, member, r]).fetchone()[0]
        from app.config import settings
        from app.media import Storage
        files = Storage(settings().media_root)
        files.folder(family, clip).mkdir(parents=True)
        files.poster(family, clip).write_bytes(b"picture")
        files.video(family, clip).write_bytes(b"0123456789")
        return str(r)

    return make


def share(who, recipe_id, name="Asha K", picture=True, video=False):
    return who.post("/api/social/share", json={"recipe_id": recipe_id, "name": name, "picture": picture, "video": video})


def feed(who, **query):
    return who.get("/api/social", params=query).json()


def rate(who, post, stars, body="", name="Tester"):
    return who.put(f"/api/social/{post}/rating", json={"stars": stars, "body": body, "name": name}).status_code


def test_nothing_is_public_until_the_teacher_shares_it(family, browser, recipe):
    ravi, add = family("Secretive")
    asha, word = add("Asha"), f"dal{uuid4().hex[:8]}"
    r = recipe(asha, word)
    stranger = browser()
    assert feed(stranger, search=word) == []
    assert asha.get(f"/api/recipes/{r}").json()["shared"] is None
    assert share(ravi, r).status_code == 403
    post = share(asha, r).json()
    seen = feed(stranger, search=word)
    assert [(p["title"], p["cook"], p["picture"], p["video"], p["ratings"]) for p in seen] == [(word, "Asha K", True, False, 0)]
    page = stranger.get(f"/api/social/{post}")
    assert page.json()["guide"]["steps"][0]["text"] == "Boil"
    for private in ("Secretive", "Ravi", "Relative", mine(asha), r):
        assert private not in page.text, private
    assert stranger.get(f"/api/social/{post}/picture").content == b"picture"
    assert stranger.get(f"/api/social/{post}/video").status_code == 404, "the video wasn't shared"
    assert stranger.get(f"/api/recipes/{r}").status_code == 401
    assert ravi.get("/api/recipes").json()[0]["social"] is True


def test_sharing_can_be_changed_and_undone(family, browser, recipe, owner_db):
    ravi, add = family("Undo")
    asha = add("Asha")
    r = recipe(asha)
    post = share(asha, r, video=True).json()
    stranger = browser()
    assert stranger.get(f"/api/social/{post}/video", headers={"range": "bytes=2-4"}).content == b"234"
    now = asha.get(f"/api/recipes/{r}").json()
    better = GUIDE | {"title": "Asha's better dal"}
    assert asha.put(f"/api/recipes/{r}", json={"base": now["version"], "guide": better}).status_code == 204
    assert stranger.get(f"/api/social/{post}").json()["title"] == "Asha's dal", "changes don't go public by themselves"
    assert asha.get(f"/api/recipes/{r}").json()["shared"]["outdated"] is True
    assert share(asha, r, picture=False).json() == post
    assert stranger.get(f"/api/social/{post}").json()["title"] == "Asha's better dal"
    assert stranger.get(f"/api/social/{post}/video").status_code == 404
    assert ravi.delete(f"/api/social/share/{r}").status_code == 204, "an organiser can take it down"
    assert stranger.get(f"/api/social/{post}").status_code == 404
    share(asha, r)
    assert asha.delete(f"/api/recipes/{r}").status_code == 204
    assert owner_db.execute("SELECT count(*) FROM posts WHERE recipe_id = %s", [r]).fetchone() == (0,)


def test_unconfirmed_amounts_are_not_shared(family, recipe):
    ravi, _ = family("Careful")
    assert share(ravi, recipe(ravi, check=["Toor dal: 1 cup"])).status_code == 409


def test_other_families_rate_save_and_follow(family, browser, recipe):
    ravi, add = family("Cooks")
    asha, word = add("Asha"), f"dal{uuid4().hex[:8]}"
    post, plain = share(asha, recipe(asha, word)).json(), share(ravi, recipe(ravi, f"{word} two"), "Ravi").json()
    lee, add_lee = family("Eaters")
    kim = add_lee("Kim")
    assert browser().put(f"/api/social/{post}/rating", json={"stars": 5}).status_code == 401
    assert rate(ravi, post, 5) == 403, "not your own family"
    assert lee.put(f"/api/social/{post}/rating", json={"stars": 5}).status_code == 422, "a public name comes first"
    assert (rate(lee, post, 2), rate(lee, post, 4, "Lovely"), rate(kim, post, 5, name="Kim")) == (204, 204, 204)
    assert rate(lee, post, 6) == 422
    page = lee.get(f"/api/social/{post}").json()
    assert (page["stars"], page["ratings"], page["my_stars"], page["ours"]) == (4.5, 2, 4, False)
    assert page["reviews"][0] | {"id": 0, "created_at": 0} == {
        "id": 0, "cook": "Tester", "stars": 4, "body": "Lovely", "mine": True, "created_at": 0}
    assert asha.get("/api/social/me").json()["new_ratings"] == 2
    asha.post("/api/social/seen")
    assert asha.get("/api/social/me").json()["new_ratings"] == 0
    assert [p["id"] for p in feed(lee, search=word, sort="top")] == [post, plain]
    assert [p["id"] for p in feed(lee, search=word)] == [plain, post]

    assert lee.post(f"/api/social/{post}/save").status_code == 204
    assert [p["id"] for p in feed(kim, show="saved")] == [post], "the shelf belongs to the family"
    assert feed(ravi, show="saved") == [] == feed(browser(), show="saved")
    cook = page["cook_id"]
    assert lee.post(f"/api/social/cooks/{cook}/follow").status_code == 204
    assert [p["id"] for p in feed(lee, show="following")] == [post]
    assert feed(kim, show="following") == [], "but following is personal"
    assert asha.post(f"/api/social/cooks/{cook}/follow").status_code == 409
    assert kim.get(f"/api/social/cooks/{cook}").json() == {
        "id": cook, "name": "Asha K", "dishes": 1, "following": False, "mine": False}
    lee.delete(f"/api/social/cooks/{cook}/follow")
    lee.delete(f"/api/social/{post}/save")
    lee.delete(f"/api/social/{post}/rating")
    page = lee.get(f"/api/social/{post}").json()
    assert (page["following"], page["saved"], page["ratings"]) == (False, False, 1)


def test_reports_hide_things_until_someone_looks(family, browser, recipe, owner_db):
    ravi, _ = family("Reported")
    r = recipe(ravi)
    post = share(ravi, r, "Ravi").json()
    readers = [family(f"Reader {n}")[0] for n in range(3)]
    rate(readers[0], post, 1, "something rude")
    comment = ravi.get(f"/api/social/{post}").json()["reviews"][0]["id"]
    for n, who in enumerate([ravi, *readers[1:]]):
        for _ in range(1 if n == 2 else 2):  # reporting twice counts once
            assert who.post(f"/api/social/{post}/report", json={"reason": "rude", "rating_id": comment}).status_code == 204
        assert ravi.get(f"/api/social/{post}").json()["ratings"] == (0 if n == 2 else 1)
    assert rate(readers[0], post, 1, "ruder") == 204
    assert ravi.get(f"/api/social/{post}").json()["reviews"] == [], "writing it again doesn't bring it back"
    for who in readers:
        who.post(f"/api/social/{post}/report", json={"reason": "not food"})
    assert browser().get(f"/api/social/{post}").status_code == 404
    assert browser().get(f"/api/social/{post}/picture").status_code == 404
    assert ravi.get(f"/api/recipes/{r}").json()["shared"]["hidden"] is True
    assert ravi.delete(f"/api/social/share/{r}").status_code == 409
    listed = {str(x[0]): x for x in owner_db.execute(moderate.LIST).fetchall()}
    assert listed[post][4:] == (True, ["not food"] * 3) and listed[comment][1] == "comment"
    assert moderate.decide(owner_db, "show", post) and not moderate.decide(owner_db, "hide", str(UUID(int=1)))
    assert browser().get(f"/api/social/{post}").status_code == 200


def test_leaving_removes_the_public_side_too(family, browser, recipe):
    _, add = family("Leaving")
    asha = add("Asha")
    post = share(asha, recipe(asha)).json()
    lee, _ = family("Stays")
    lee.post(f"/api/social/{post}/save")
    assert asha.post("/api/me/delete", json={"name": "Asha"}).status_code == 204
    assert browser().get(f"/api/social/{post}").status_code == 404
    assert feed(lee, show="saved") == []
