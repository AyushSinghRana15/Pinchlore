"""Fills a running practice-mode app with two invented families: npm run demo

Everything goes through the public API, as real people would do it. Prints a sign-in link for each person.
"""

import sys
import time
import uuid
from pathlib import Path

import httpx

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4310"
HERE = Path(__file__).parent


class Someone:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=URL, headers={"origin": URL}, timeout=30)

    def get(self, path: str):
        return self.http.get(path).raise_for_status().json()

    def post(self, path: str, body: dict | None = None):
        r = self.http.post(path, json=body or {}).raise_for_status()
        return r.json() if r.content and r.content != b"null" else None

    def say(self, text: str) -> None:
        self.post("/api/messages", {"body": text, "client_id": str(uuid.uuid4())})

    def hear(self, words: str) -> None:
        self.until(lambda: any(words in m["body"] for m in self.get("/api/messages") if m["sender"] == "agent"), words)

    def until(self, check, what: str) -> None:
        for _ in range(300):
            if check():
                return
            time.sleep(0.2)
        raise SystemExit(f"Gave up waiting for: {what}")

    def film(self, kind: str, recipe: str, file: str) -> str:
        self.post("/api/me", {"agree_to_recordings": True})
        data = (HERE / file).read_bytes()
        made = self.post("/api/recordings", {"kind": kind, "size": len(data), "recipe_id": recipe})["id"]
        self.http.patch(f"/api/recordings/{made}/data", content=data, headers={
            "upload-offset": "0", "content-type": "application/offset+octet-stream"}).raise_for_status()
        return made


def correct(who: Someone, recipe: str, guide: dict) -> None:
    now = who.get(f"/api/recipes/{recipe}")
    who.http.put(f"/api/recipes/{recipe}", json={"base": now["version"], "guide": guide}).raise_for_status()


def step(text: str, done_when: str | None = None, at: float | None = None) -> dict:
    return {"text": text, "done_when": done_when, "video_seconds": at}


ravi = Someone()
ravi.post("/api/families", {"family_name": "Kapoor", "you": {"name": "Ravi", "relation": "Grandson", "language": "English"}})
if not ravi.get("/api/family")["practice"]:
    ravi.post("/api/family/delete", {"name": "Kapoor"})
    raise SystemExit("The demo is for practice mode. Start the app with AI_MODE=scripted.")


def join(name: str, relation: str) -> Someone:
    link = ravi.post("/api/members", {"name": name, "relation": relation, "language": "English"})["link"]
    person = Someone()
    person.post("/api/invites/accept", {"token": link.split("#")[1]})
    return person


asha, meena = join("Asha", "Grandmother"), join("Meena", "Aunt")

ravi.say("I want to learn Asha's dal recipe")
asha.hear("learn your dal")
dal = asha.get("/api/family")["video_wanted"]["recipe_id"]
asha.film("lesson", dal, "asha.mp4")
asha.hear("main ingredient")
asha.say("One small steel cup, the one with the dent")
asha.hear("How can you tell")
asha.say("The onions must be dark brown, darker than you think. That is the whole taste.")
asha.hear("saved in the family library")
correct(asha, dal, {
    "title": "Asha's Sunday dal", "summary": "Soft yellow dal finished with onions fried dark in ghee.",
    "ingredients": [{"name": "Toor dal", "amount": "1 small steel cup"}, {"name": "Turmeric", "amount": "a pinch"}, {"name": "Onion", "amount": "1, sliced thin"},
                    {"name": "Ghee", "amount": "2 spoons"}, {"name": "Cumin seeds", "amount": None}, {"name": "Coriander leaves", "amount": None}],
    "tools": ["Pressure cooker", "Flat pan"],
    "steps": [step("Wash the dal until the water runs clear.", "You can see your fingers through the water", 1),
              step("Cover with water and add the turmeric.", None, 5),
              step("Close the lid and pressure cook.", "3 whistles", 9),
              step("Fry the onions slowly in ghee.", "Dark brown, darker than you think", 13),
              step("Add the cumin and let it crackle.", None, 17),
              step("Pour everything over the dal and add coriander.", None, 21)],
    "tips": ["Don't rush the onions. They are the whole taste."], "not_known": ["How much salt"]})

attempt = ravi.film("attempt", dal, "ravi.mp4")
ravi.hear("I noticed something")
ravi.post(f"/api/attempts/{attempt}/ask", {"difference": 0})
asha.hear("the onions stayed pale")
asha.say("Yes, it matters! Ten more minutes on a low flame.")
ravi.hear("Ten more minutes")

ravi.say("I want to learn Meena's lemon pickle recipe")
meena.hear("learn your lemon pickle")
meena.say("Cut the lemons, salt them, and leave the jar in the sun")
meena.hear("main ingredient")
meena.say("Twelve lemons")
meena.hear("How can you tell")
meena.say("When the skins go soft and brown")
meena.hear("saved in the family library")
pickle = next(r["id"] for r in meena.get("/api/recipes") if "pickle" in r["dish"])
correct(meena, pickle, {
    "title": "Meena's sun pickle", "summary": "Lemons, salt and patience.", "tools": ["Glass jar"],
    "ingredients": [{"name": "Lemons", "amount": "12"}, {"name": "Salt", "amount": None}],
    "steps": [step("Cut the lemons and rub them with salt."), step("Leave the jar in the sun and shake it every day.", "The skins go soft and brown")],
    "tips": ["Never use a wet spoon."], "not_known": ["How much salt"]})

ravi.say("I want to learn Asha's kheer recipe")  # left waiting, so there is something to do
asha.hear("learn your kheer")


# A second family, so the public recipes have cooks and ratings from outside the first one.
tobi = Someone()
tobi.post("/api/families", {"family_name": "Okafor", "you": {"name": "Tobi", "relation": "Son", "language": "English"}})
invite = tobi.post("/api/members", {"name": "Ngozi", "relation": "Mother", "language": "English"})["link"]
ngozi = Someone()
ngozi.post("/api/invites/accept", {"token": invite.split("#")[1]})
tobi.say("I want to learn Ngozi's jollof rice recipe")
ngozi.hear("learn your jollof")
ngozi.say("Blend the peppers and tomatoes, fry them well, then steam the rice in it")
ngozi.hear("main ingredient")
ngozi.say("Three cups")
ngozi.hear("How can you tell")
ngozi.say("When the oil floats and the bottom just begins to catch")
ngozi.hear("saved in the family library")
jollof = ngozi.get("/api/recipes")[0]["id"]
correct(ngozi, jollof, {
    "title": "Party jollof rice", "summary": "Smoky rice in fried pepper sauce, with a bottom that just catches.", "tools": ["Heavy pot with a lid"],
    "ingredients": [{"name": "Long grain rice", "amount": "3 cups"}, {"name": "Red peppers", "amount": "4"}, {"name": "Tomatoes", "amount": "5"},
                    {"name": "Onions", "amount": "2"}, {"name": "Bay leaves", "amount": None}],
    "steps": [step("Blend the peppers, tomatoes and one onion."), step("Fry the sauce in oil.", "The oil floats on top"),
              step("Add the washed rice and bay leaves, cover, and steam on low."), step("Leave it a little longer than feels right.", "The bottom just begins to catch")],
    "tips": ["The smoky bottom is the best part. Share it."], "not_known": []})


def share(who: Someone, recipe: str, name: str, film: bool = False) -> str:
    return who.post("/api/social/share", {"recipe_id": recipe, "name": name, "picture": film, "video": film})


def rate(who: Someone, post: str, name: str, stars: int, words: str) -> None:
    who.http.put(f"/api/social/{post}/rating", json={"stars": stars, "body": words, "name": name}).raise_for_status()


public_jollof = share(ngozi, jollof, "Ngozi's kitchen")
share(meena, pickle, "Meena K")
public_dal = share(asha, dal, "Asha K", film=True)
rate(tobi, public_dal, "Tobi", 5, "I stopped the onions too early the first time. The second time I trusted her, and she was right.")
rate(ngozi, public_dal, "Ngozi's kitchen", 4, "Lovely. I added a little more turmeric.")
rate(ravi, public_jollof, "Ravi", 5, "The bottom really is the best part.")
tobi.post(f"/api/social/{public_dal}/save")
ravi.post(f"/api/social/{public_jollof}/save")

print("The Kapoor family is ready. Open each link in its own private window:")
for m in ravi.get("/api/family")["members"]:
    note = " (runs the family)" if m["organiser"] else ""
    print(f"  {m['name']}{note}: {ravi.post(f'/api/members/{m['id']}/invite', {'sign_out_devices': False})['link']}")
print(f"Two of their recipes are public, beside one from another family: {URL}/recipes")
