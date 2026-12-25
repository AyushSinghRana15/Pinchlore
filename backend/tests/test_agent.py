"""The whole journey: real API, database, Temporal workflows and scripted replies."""

import time
from datetime import datetime
from uuid import uuid4

import pytest

from app.agent import next_reminder
from app.brain import Guide, Ingredient, to_check
from app.phrases import ENGLISH, Phrasebook


@pytest.fixture(autouse=True)
def running(agents):
    return agents


def say(who, body):
    assert who.post("/api/messages", json={"body": body, "client_id": str(uuid4())}).status_code == 202


def heard(who):
    return [m["body"] for m in who.get("/api/messages").json() if m["sender"] == "agent"]


def wait_for(who, words, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = [b for b in heard(who) if words in b]
        if found:
            return found[-1]
        time.sleep(0.05)
    raise AssertionError(f"never heard {words!r}, only {heard(who)}")


def taught(ravi, asha, dish="dal"):
    """Asha teaches a dish in words and answers both questions."""
    say(ravi, f"I want to learn Asha's {dish} recipe")
    wait_for(asha, f"Ravi would love to learn your {dish}")
    say(asha, "Boil the lentils until soft")
    wait_for(asha, f"do you use for your {dish}")
    say(asha, "A small steel cup")
    wait_for(asha, "How can you tell")
    say(asha, "When it stops foaming")
    wait_for(asha, "saved in the family library")


def test_a_request_becomes_a_recipe(family):
    ravi, add = family("Journey")
    asha, meena = add("Asha"), add("Meena")
    say(ravi, "I want to learn Asha's dal recipe")
    wait_for(ravi, "I'll ask Asha")
    wait_for(asha, "Ravi would love to learn your dal")
    say(asha, "Boil the lentils until soft")
    wait_for(asha, "How much of the main ingredient")
    assert not any("How can you tell" in b for b in heard(asha)), "one question at a time"
    assert not any("shared it" in b for b in heard(ravi)), "nothing is shared until it is finished"
    say(asha, "A small steel cup")
    wait_for(asha, "How can you tell")
    say(asha, "When it stops foaming")
    wait_for(ravi, "Asha shared it! Here's Asha's dal")

    before = len(heard(asha))
    say(meena, "Can I get Asha's dal recipe?")
    wait_for(meena, "We already have this one")
    assert len(heard(asha)) == before, "nobody explains the same dish twice"


def test_a_gap_goes_to_the_relative_and_is_saved_for_everyone(family):
    ravi, add = family("Gap")
    asha, meena = add("Asha"), add("Meena")
    taught(ravi, asha)
    say(meena, "What if the dal is too thick?")
    wait_for(asha, "Meena asks: What if the dal is too thick?")
    say(asha, "Add hot water, never cold")
    wait_for(meena, "Asha answered: “Add hot water, never cold”")
    before = len(heard(asha))
    say(ravi, "What if the dal is too thick?")
    wait_for(ravi, "Add hot water")
    assert len(heard(asha)) == before


def test_one_request_at_a_time_and_no_is_fine(family):
    ravi, add = family("Queue")
    asha, meena = add("Asha"), add("Meena")
    say(ravi, "Asha's kheer recipe")
    wait_for(asha, "learn your kheer")
    say(meena, "Asha's pickle recipe")
    wait_for(meena, "I'll ask Asha")
    assert not any("pickle" in b for b in heard(asha))
    say(asha, "no thanks")
    wait_for(ravi, "would rather not share kheer")
    wait_for(asha, "Meena would love to learn your pickle")


def test_one_reminder_then_it_stops_waiting(family, agents):
    ravi, add = family("Quiet")
    asha = add("Asha")
    say(ravi, "Asha's halwa recipe")
    wait_for(asha, "learn your halwa")
    agents.skip(hours=20)
    assert not any("reminder" in b for b in heard(asha))
    agents.skip(days=2)
    wait_for(asha, "just a reminder about your halwa video")
    agents.skip(days=5)
    assert sum("reminder" in b for b in heard(asha)) == 1
    agents.skip(days=12)
    wait_for(ravi, "hasn't had the chance to help with halwa")


def test_when_the_ai_is_down_nothing_is_lost(family, agents, monkeypatch):
    ravi, add = family("Outage")
    asha = add("Asha")
    working = agents.brain.study

    async def broken(given):
        raise ConnectionError(f"offline while reading {given.notes}")

    say(ravi, "Asha's poha recipe")
    wait_for(asha, "learn your poha")
    agents.brain.study = broken
    say(asha, "Soak the rice flakes")
    agents.skip(minutes=5)
    wait_for(asha, "I'm having trouble")
    agents.brain.study = working
    agents.skip(hours=1)
    wait_for(asha, "do you use for your poha")
    assert sum("having trouble" in b for b in heard(asha)) == 1

    history = agents.histories(asha.get("/api/family").json()["me"])
    assert "ConnectionError" in history, "the failure is recorded"
    for private in ("rice flakes", "poha", "Asha", "Ravi"):
        assert private not in history, "Temporal must only ever hold IDs"


def test_families_with_the_same_names_never_mix(family):
    one, add_one = family("Same")
    two, add_two = family("Same")
    asha_one, asha_two = add_one("Asha"), add_two("Asha")
    say(one, "Asha's dal recipe")
    wait_for(asha_one, "learn your dal")
    time.sleep(0.5)
    assert len(heard(asha_two)) == 1
    assert len(heard(two)) == 1


@pytest.mark.parametrize(("now", "expected"), [
    ("2026-01-01T15:00", "2026-01-02T15:00"),
    ("2026-01-01T03:00", "2026-01-02T09:00"),
    ("2026-01-01T23:00", "2026-01-03T09:00"),
])
def test_reminders_never_come_at_night(now, expected):
    assert next_reminder(datetime.fromisoformat(now)) == datetime.fromisoformat(expected)


def test_numbers_nobody_said_are_flagged():
    guide = Guide(title="", summary="", tools=[], steps=[], tips=["Rest 10 minutes"], not_known=[], ingredients=[
        Ingredient(name="Salt", amount="2 tsp"), Ingredient(name="Dal", amount="1 cup"), Ingredient(name="Ghee", amount="3 spoons")])
    assert to_check(guide, "I use one cup of dal and ३ spoons of ghee") == ["Salt: 2 tsp", "Rest 10 minutes"]


def test_a_translation_that_drops_a_name_is_asked_for_again():
    import asyncio

    asked = []

    class Careless:
        async def translate(self, texts, language):
            asked.append(set(texts))
            good = {k: "DE " + v for k, v in texts.items()}
            bad = {"will_ask": "ohne Namen"} | ({"ready": "{name} hat es geteilt!"} if len(asked) == 1 else {})
            return good | {k: v for k, v in bad.items() if k in texts}

    book = Phrasebook(Careless())  # type: ignore[arg-type]
    asyncio.run(book.load({"German"}))
    assert asked[1] == {"ready", "will_ask"}, "only the damaged lines are asked for again"
    assert book.say("german", "ready", name="Asha", title="Dal") == "DE " + ENGLISH["ready"].format(name="Asha", title="Dal")
    assert book.say("german", "will_ask", name="Asha") == ENGLISH["will_ask"].format(name="Asha")


def test_people_are_welcomed_in_their_language(family, browser, agents):
    normal = agents.brain.translate

    async def hindi(texts, language):
        assert language == "hindi"
        return {k: "HI " + v for k, v in texts.items()}

    agents.brain.translate = hindi
    try:
        ravi, _ = family("Welcome")
        link = ravi.post("/api/members", json={"name": "Asha", "relation": "", "language": "Hindi"}).json()["link"]
        asha = browser()
        asha.post("/api/invites/accept", json={"token": link.split("#")[1]})
        wait_for(asha, "HI Hi Asha, I'm Pip")
        say(ravi, "I want to learn Asha's dal recipe")
        wait_for(asha, "HI Ravi would love to learn")
        assert not any(b.startswith("HI") for b in heard(ravi))
        assert sum("I'm Pip" in b for b in heard(asha)) == 1
    finally:
        del agents.brain.translate
        assert agents.brain.translate == normal
