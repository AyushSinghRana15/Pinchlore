"""Videos and voice messages: resumable uploads, preparation, who may watch, comparing and deleting."""

import subprocess
import time
from pathlib import Path

import pytest
from test_agent import heard, say, taught, wait_for

from app.config import settings
from app.push import known_service


@pytest.fixture(autouse=True)
def running(agents):
    return agents


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="session")
def clip(tmp_path_factory) -> bytes:
    """Three seconds of test picture and tone, with a location written into it."""
    path = tmp_path_factory.mktemp("clip") / "clip.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=1920x1080:d=3:r=10", "-f", "lavfi", "-i", "sine=d=3", "-shortest", "-preset", "ultrafast",
           "-metadata", "location=+12.9716+077.5946/", "-metadata", "title=secret-title", path)
    return path.read_bytes()


def agree(who):
    assert who.post("/api/me", json={"agree_to_recordings": True}).status_code == 204


def start(who, kind, size, recipe=None):
    return who.post("/api/recordings", json={"kind": kind, "size": size, "recipe_id": recipe})


def patch(who, recording, offset, data):
    return who.patch(f"/api/recordings/{recording}/data", content=data, headers={
        "upload-offset": str(offset), "content-type": "application/offset+octet-stream"})


def send(who, kind, data, recipe=None):
    r = start(who, kind, len(data), recipe)
    assert r.status_code == 201, r.text
    assert patch(who, r.json()["id"], 0, data).status_code == 204
    return r.json()["id"]


def filmed(ravi, asha, clip, dish="dal"):
    """Asha films a dish and answers both questions. Returns the recipe and her recording."""
    say(ravi, f"I want to learn Asha's {dish} recipe")
    wait_for(asha, f"learn your {dish}")
    agree(asha)
    recipe = asha.get("/api/family").json()["video_wanted"]["recipe_id"]
    recording = send(asha, "lesson", clip, recipe)
    wait_for(asha, "main ingredient")
    return recipe, recording


def finish(asha):
    say(asha, "A small steel cup")
    wait_for(asha, "How can you tell")
    say(asha, "When it stops foaming")
    wait_for(asha, "saved in the family library")


def eventually(check, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := check():
            return found
        time.sleep(0.05)
    raise AssertionError("it never happened")


def test_a_filmed_recipe(family, clip):
    ravi, add = family("Filmed")
    asha, meena = add("Asha"), add("Meena")
    recipe, recording = filmed(ravi, asha, clip)
    url = f"/api/recordings/{recording}/file"
    assert asha.get(url).status_code == 200, "she can watch her own video"
    assert ravi.get(url).status_code == 404, "nobody else can until the recipe is finished"
    assert ravi.get(f"/api/recipes/{recipe}").status_code == 404
    finish(asha)
    video = meena.get(url)
    assert video.status_code == 200 and video.headers["content-type"] == "video/mp4"
    assert b"secret-title" not in video.content and b"+12.9716" not in video.content, "location and titles are removed"
    part = meena.get(url, headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100, "phones need to jump around in a video"
    assert meena.get(f"/api/recordings/{recording}/poster").headers["content-type"] == "image/jpeg"
    full = meena.get(f"/api/recipes/{recipe}").json()
    assert full["lesson"] == recording and 2.5 < full["lesson_seconds"] < 3.5 and not full["mine"]
    assert [t["answer"] for t in full["told"]] == ["A small steel cup", "When it stops foaming"]
    card = meena.get("/api/recipes").json()[0]
    assert card["teacher"] == "Asha" and card["poster"] == recording


def test_an_interrupted_upload_continues(family, clip):
    ravi, add = family("Interrupted")
    asha = add("Asha")
    say(ravi, "I want to learn Asha's dal recipe")
    wait_for(asha, "learn your dal")
    recipe = asha.get("/api/family").json()["video_wanted"]["recipe_id"]
    assert start(asha, "lesson", len(clip), recipe).status_code == 403, "she must agree first"
    agree(asha)
    recording = start(asha, "lesson", len(clip), recipe).json()["id"]
    half = len(clip) // 2
    assert patch(asha, recording, 0, clip[:half]).headers["upload-offset"] == str(half)
    assert patch(asha, recording, 0, clip[:half]).status_code == 409, "the wrong place is refused"
    assert patch(ravi, recording, half, clip[half:]).status_code == 404, "someone else's upload doesn't exist for you"
    assert asha.head(f"/api/recordings/{recording}/data").headers["upload-offset"] == str(half)
    assert patch(asha, recording, half, clip[half:] + b"extra").status_code == 413, "more than announced"
    at = int(asha.head(f"/api/recordings/{recording}/data").headers["upload-offset"])
    assert patch(asha, recording, at, clip[at:]).status_code == 204
    wait_for(asha, "main ingredient")


def test_a_file_that_is_not_a_video(family):
    ravi, add = family("Not a video")
    asha = add("Asha")
    say(ravi, "I want to learn Asha's dal recipe")
    wait_for(asha, "learn your dal")
    agree(asha)
    recipe = asha.get("/api/family").json()["video_wanted"]["recipe_id"]
    playlist = b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n"
    send(asha, "lesson", playlist, recipe)
    eventually(lambda: len(heard(asha)) >= 4)
    assert eventually(lambda: asha.get("/api/family").json()["video_wanted"]), "she can try again"
    assert not any("main ingredient" in b for b in heard(asha))


def test_uploads_nobody_asked_for(family, clip):
    ravi, add = family("Unasked")
    asha = add("Asha")
    agree(asha)
    taught(ravi, asha)
    recipe = ravi.get("/api/recipes").json()[0]["id"]
    assert start(asha, "lesson", 100, recipe).status_code == 409
    assert start(asha, "attempt", 100, recipe).status_code == 404, "your own recipe isn't something to try"
    assert start(asha, "voice", 26_000_000).status_code == 413


def test_a_voice_message_is_understood(family, clip, agents):
    ravi, add = family("Voice")
    asha = add("Asha")
    agree(ravi)
    agents.speech.words = "I want to learn Asha's kheer recipe"
    try:
        recording = send(ravi, "voice", clip)
        wait_for(asha, "Ravi would love to learn your kheer")
    finally:
        agents.speech.words = "Practice recording"
    mine = [m for m in ravi.get("/api/messages").json() if m["recording"]]
    assert mine[0]["body"] == "I want to learn Asha's kheer recipe" and mine[0]["recording"] == recording
    assert ravi.get(f"/api/recordings/{recording}/file").headers["content-type"] == "audio/mp4"
    assert asha.get(f"/api/recordings/{recording}/file").status_code == 404


def test_my_try_becomes_a_question(family, clip):
    ravi, add = family("Try")
    asha, meena = add("Asha"), add("Meena")
    recipe, lesson = filmed(ravi, asha, clip)
    finish(asha)
    agree(ravi)
    attempt = send(ravi, "attempt", clip, recipe)
    wait_for(ravi, "I noticed something")
    mine = ravi.get(f"/api/recipes/{recipe}").json()
    assert mine["asks_left"] == 2 and mine["attempts"][0]["differences"][0]["title"] == "Colour of the onions"
    assert meena.get(f"/api/recipes/{recipe}").json()["attempts"] == [], "a try is private"
    file = f"/api/recordings/{attempt}/file"
    assert asha.get(file).status_code == 404, "she hasn't been asked about it yet"
    assert meena.post(f"/api/attempts/{attempt}/ask", json={"difference": 0}).status_code == 404
    assert ravi.post(f"/api/attempts/{attempt}/ask", json={"difference": 5}).status_code == 404
    for _ in range(2):  # a double tap asks once
        assert ravi.post(f"/api/attempts/{attempt}/ask", json={"difference": 0}).status_code == 202
    wait_for(asha, "the onions stayed pale")
    asked = [m for m in asha.get("/api/messages").json() if m["clips"]]
    assert len(asked) == 1 and asked[0]["clips"]["attempt"] == attempt and asked[0]["clips"]["lesson"] == lesson
    assert asha.get(file).status_code == 200 and meena.get(file).status_code == 404
    say(asha, "Yes, wait until they are brown")
    eventually(lambda: any("brown" in t["answer"] for t in ravi.get(f"/api/recipes/{recipe}").json()["told"]))
    # Two answers while it was written, then this one.
    eventually(lambda: len(ravi.get(f"/api/recipes/{recipe}").json()["versions"]) == 4)


def test_a_correction_survives_the_ai(family, clip, agents):
    """Asha saves a correction while the AI is busy with an older copy."""
    ravi, add = family("Meanwhile")
    asha = add("Asha")
    recipe, _ = filmed(ravi, asha, clip)
    finish(asha)
    url, seen = f"/api/recipes/{recipe}", []
    normal = agents.brain.study

    async def slow(given):
        seen.append(given.previous.title)
        if len(seen) == 1:
            old = asha.get(url).json()
            guide = old["guide"] | {"title": "Corrected", "tips": ["Use 7 cloves"]}
            assert asha.put(url, json={"base": old["version"], "guide": guide}).status_code == 204
        return await normal(given)

    agents.brain.study = slow
    try:
        say(ravi, "Can I use a pressure cooker for the dal?")
        wait_for(asha, "pressure cooker")
        say(asha, "Yes, three whistles")
        eventually(lambda: len(seen) == 2)
        wait_for(ravi, "three whistles")
    finally:
        del agents.brain.study
    now = ravi.get(url).json()
    assert seen[1] == "Corrected" and now["guide"]["title"] == "Corrected"
    assert now["guide"]["tips"] == ["Use 7 cloves", "Yes, three whistles"]
    assert now["check"] == [], "what she confirmed isn't questioned again"


def test_only_the_teacher_corrects_and_deletes(family, clip):
    ravi, add = family("Correct")
    asha = add("Asha")
    recipe, recording = filmed(ravi, asha, clip)
    finish(asha)
    url = f"/api/recipes/{recipe}"
    old = asha.get(url).json()
    guide = old["guide"] | {"title": "Asha's best dal"}
    assert ravi.put(url, json={"base": old["version"], "guide": guide}).status_code == 403
    assert asha.put(url, json={"base": old["version"], "guide": guide}).status_code == 204
    assert asha.put(url, json={"base": old["version"], "guide": guide}).status_code == 409, "an old copy can't overwrite a newer one"
    new = ravi.get(url).json()
    assert new["guide"]["title"] == "Asha's best dal" and new["check"] == [] and new["versions"][0]["reason"] == "Asha corrected it"
    assert ravi.get(f"{url}/versions/{old['version']}").json()["title"] == old["guide"]["title"]
    assert [r["title"] for r in ravi.get("/api/recipes?search=best").json()] == ["Asha's best dal"]
    assert ravi.get("/api/recipes?search=pizza").json() == []
    folders = list(Path(settings().media_root).glob(f"*/{recording}"))
    assert folders
    assert ravi.delete(url).status_code == 403
    assert asha.delete(url).status_code == 204
    assert ravi.get(url).status_code == 404 and ravi.get("/api/recipes").json() == []
    eventually(lambda: not folders[0].exists())


def test_another_family_sees_nothing(family, clip):
    ravi, add = family("Inside")
    asha = add("Asha")
    recipe, recording = filmed(ravi, asha, clip)
    finish(asha)
    stranger, _ = family("Outside")
    assert stranger.get(f"/api/recipes/{recipe}").status_code == 404
    assert stranger.delete(f"/api/recipes/{recipe}").status_code == 404
    assert stranger.get(f"/api/recordings/{recording}/file").status_code == 404
    assert stranger.get("/api/recipes").json() == []


def test_leaving_removes_everything(family, clip):
    ravi, add = family("Leaving")
    asha, meena = add("Asha"), add("Meena")
    _, recording = filmed(ravi, asha, clip)
    finish(asha)
    root = Path(settings().media_root)
    folder = next(root.glob(f"*/{recording}"))
    assert asha.post("/api/me/delete", json={"name": "Someone"}).status_code == 422
    assert asha.post("/api/me/delete", json={"name": "asha"}).status_code == 204
    assert asha.get("/api/family").status_code == 401
    assert ravi.get("/api/recipes").json() == []
    eventually(lambda: not folder.exists())
    assert ravi.post("/api/me/delete", json={"name": "Ravi"}).status_code == 409
    assert meena.post("/api/family/delete", json={"name": "Leaving"}).status_code == 403
    agree(ravi)
    send(ravi, "voice", clip)
    assert folder.parent.exists()
    assert ravi.post("/api/family/delete", json={"name": "Leaving"}).status_code == 204
    assert meena.get("/api/family").status_code == 401
    eventually(lambda: not folder.parent.exists())


def test_notifications_only_go_to_real_services(family):
    ravi, _ = family("Push")
    keys = {"p256dh": "B" * 87, "auth": "a" * 22}
    for bad in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://evil.com/fcm.googleapis.com",
                "https://fcm.googleapis.com.evil.com/x", "https://a@fcm.googleapis.com/x", "https://fcm.googleapis.com:22/x"):
        assert ravi.post("/api/notifications", json={"endpoint": bad, **keys}).status_code == 422, bad
    good = "https://web.push.apple.com/abc"
    assert known_service(good) == good
    assert ravi.post("/api/notifications", json={"endpoint": good, **keys}).status_code == 204
    assert ravi.post("/api/notifications/off", json={"endpoint": good}).status_code == 204
