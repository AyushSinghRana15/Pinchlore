"""Runs the agent (python -m app.worker) or the media steps (python -m app.worker media)."""

import asyncio
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from temporalio.client import Client
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.worker import Worker

from . import telemetry
from .agent import Agent
from .brain import Brain, ScriptedBrain, ScriptedSpeech, Speech
from .config import Settings, settings
from .db import Database
from .media import Storage
from .openrouter import LiveBrain, OpenRouter, WhisperSpeech
from .phrases import Phrasebook
from .privacy import QuietErrors
from .push import Notifier
from .recordings import Recordings
from .relay import relay
from .workflows import MEDIA_QUEUE, QUEUE, Attempt, Conversation, Notify, RelativeInbox, RemoveFiles, Request

log = logging.getLogger(__name__)


def make_ai(s: Settings, db: Database) -> tuple[Brain, Speech]:
    if s.ai_mode == "scripted":
        return ScriptedBrain(), ScriptedSpeech()
    if not s.openrouter_api_key.get_secret_value():
        raise SystemExit("AI_MODE is live but OPENROUTER_API_KEY is empty. Add it to .env, or use AI_MODE=scripted.")
    router = OpenRouter(s, db)
    return LiveBrain(router, s), WhisperSpeech(router, s)


@asynccontextmanager
async def agent_worker(s: Settings, client: Client, db: Database, brain: Brain) -> AsyncIterator[None]:
    book = Phrasebook(brain)
    steps = [*Agent(db, brain, Storage(s.media_root), book).steps(), Notifier(db, book, s).notify]
    worker = Worker(
        client, task_queue=QUEUE, workflows=[Conversation, RelativeInbox, Request, Attempt, Notify, RemoveFiles],
        activities=steps, interceptors=[QuietErrors()], graceful_shutdown_timeout=timedelta(seconds=10))
    async with worker, asyncio.TaskGroup() as tasks:
        relaying = tasks.create_task(relay(s, client))
        try:
            yield
        finally:
            relaying.cancel()


@asynccontextmanager
async def media_worker(s: Settings, client: Client, db: Database, brain: Brain, speech: Speech) -> AsyncIterator[None]:
    storage = Storage(s.media_root)

    async def tidy() -> None:
        while True:
            if removed := await asyncio.to_thread(storage.sweep):
                log.info("Removed %d unfinished uploads", removed)
            await asyncio.sleep(86400)

    worker = Worker(
        client, task_queue=MEDIA_QUEUE, activities=Recordings(db, storage, speech, Phrasebook(brain)).steps(),
        # One video at a time keeps a small server responsive.
        max_concurrent_activities=2, interceptors=[QuietErrors()], graceful_shutdown_timeout=timedelta(seconds=10))
    async with worker, asyncio.TaskGroup() as tasks:
        tidying = tasks.create_task(tidy())
        try:
            yield
        finally:
            tidying.cancel()


async def main(kind: str) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    s = settings()
    telemetry.start(kind, s.otel_exporter_otlp_endpoint)
    db = Database(s)
    brain, speech = make_ai(s, db)
    client = await connect(s.temporal_address)
    async with media_worker(s, client, db, brain, speech) if kind == "media" else agent_worker(s, client, db, brain):
        log.info("The %s worker started (%s AI)", kind, s.ai_mode)
        await asyncio.Event().wait()


async def connect(address: str) -> Client:
    while True:
        try:
            return await Client.connect(address, interceptors=[TracingInterceptor()])
        except RuntimeError as error:
            log.info("Waiting for Temporal: %s", str(error)[:100])
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main("media" if sys.argv[1:] == ["media"] else "agent"))
