"""The AI client: what is sent, what is recorded, and when it refuses to spend more."""

import asyncio
import json
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr

from app.brain import Person, RouteInput
from app.config import settings
from app.db import Database
from app.openrouter import AIUnavailable, BudgetReached, LiveBrain, OpenRouter, WhisperSpeech, paying

ROUTE = {"kind": "other", "dish": None, "member_id": None, "guide_id": None, "reply": "Hello"}
ME = Person(id="1", name="Ravi", relation="", language="English")
GIVEN = RouteInput(agent="Pip", member=ME, members=[ME], text="a private secret", recent=[], pending=None, guides=[])


def ask(family_id, reply, work=lambda brain, speech: brain.route(GIVEN), budget=1.0):
    """Runs one AI call against a pretend OpenRouter. Returns the result and the requests it received."""
    seen = []

    def answer(request):
        seen.append((request, json.loads(request.content)))
        return reply

    async def run():
        s = settings().model_copy(update={"openrouter_api_key": SecretStr("main"), "openrouter_api_key_speech": SecretStr("speech"),
                                          "daily_budget_usd": budget})
        db = Database(s)
        router = OpenRouter(s, db)
        router._http = httpx.AsyncClient(base_url="https://ai.test/", transport=httpx.MockTransport(answer))
        try:
            with paying(UUID(family_id)):
                return await work(LiveBrain(router, s), WhisperSpeech(router, s))
        finally:
            await db.engine.dispose()

    return asyncio.run(run()), seen


def reply(content=None, status=200, finish="stop", cost=0.002):
    return httpx.Response(status, json={
        "choices": [{"finish_reason": finish, "message": {"content": json.dumps(content or ROUTE)}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}})


@pytest.fixture
def spender(family):
    organiser, _ = family("Spender")
    return organiser.get("/api/family").json()


def family_of(owner_db, me):
    return str(owner_db.execute("SELECT family_id FROM members WHERE id = %s", [me["me"]]).fetchone()[0])


def test_requests_ask_for_no_storage_and_costs_are_recorded(spender, owner_db):
    fid = family_of(owner_db, spender)
    got, [(request, body)] = ask(fid, reply())
    assert got.reply == "Hello" and request.headers["authorization"] == "Bearer main"
    assert body["provider"] == {"zdr": True, "require_parameters": True}
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["additionalProperties"] is False and set(schema["required"]) == set(ROUTE)
    row = owner_db.execute("SELECT kind, tokens_in, tokens_out, cost_usd::float, outcome, ai_calls::text FROM ai_calls "
                           "WHERE family_id = %s", [fid]).fetchone()
    assert row[:5] == ("route", 10, 5, 0.002, "ok")
    assert "secret" not in row[5], "what was said is never recorded"


def test_the_daily_limit_stops_spending(spender, owner_db):
    fid = family_of(owner_db, spender)
    ask(fid, reply(cost=0.5), budget=0.5)
    with pytest.raises(BudgetReached):
        ask(fid, reply(), budget=0.5)


@pytest.mark.parametrize("bad", [reply(status=500), reply(finish="length"), reply({"kind": "nonsense"}),
                                 httpx.Response(200, json={"error": {"message": "no"}}), httpx.Response(502, text="<html>")])
def test_bad_replies_are_failures(spender, owner_db, bad):
    with pytest.raises(AIUnavailable):
        ask(family_of(owner_db, spender), bad)


def test_speech_times_continue_across_pieces(spender, owner_db):
    heard = httpx.Response(200, json={"text": "x", "segments": [{"start": 1.5, "text": " Wash the dal "}, {"start": 3, "text": " "}],
                                      "usage": {"cost": 0.0001}})
    got, seen = ask(family_of(owner_db, spender), heard, lambda brain, speech: speech.transcribe([(0.0, b"a"), (600.0, b"b")]))
    assert [(s.seconds, s.text) for s in got] == [(1.5, "Wash the dal"), (601.5, "Wash the dal")]
    assert all(b["provider"] == {"zdr": True} and r.headers["authorization"] == "Bearer speech" for r, b in seen)


def test_traces_leave_out_searches_and_visitors(server, family):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    spans = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    trace.set_tracer_provider(provider)
    organiser, _ = family("Traced")
    organiser.get("/api/recipes?search=grandmas-secret")
    done = spans.get_finished_spans()
    text = " ".join(s.to_json() for s in done)
    assert "/api/recipes" in text and "grandmas-secret" not in text
    for visitor in ("net.peer.ip", "client.address", "http.user_agent"):
        assert not any((s.attributes or {}).get(visitor) for s in done)
