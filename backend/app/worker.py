"""Runs the agent: python -m app.worker"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from temporalio.client import Client
from temporalio.worker import Worker

from .agent import Agent
from .brain import Brain, ScriptedBrain
from .config import Settings, settings
from .db import Database
from .privacy import QuietErrors
from .relay import relay
from .workflows import QUEUE, Conversation, RelativeInbox, Request

log = logging.getLogger(__name__)


def make_brain(s: Settings) -> Brain:
    return ScriptedBrain()


@asynccontextmanager
async def serve(s: Settings, client: Client, brain: Brain) -> AsyncIterator[None]:
    db = Database(s)
    agent = Agent(db, brain)
    worker = Worker(client, task_queue=QUEUE, workflows=[Conversation, RelativeInbox, Request], activities=agent.steps(),
                    interceptors=[QuietErrors()])
    async with worker, asyncio.TaskGroup() as tasks:
        relaying = tasks.create_task(relay(s, client))
        yield
        relaying.cancel()
    await db.engine.dispose()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    s = settings()
    async with serve(s, await connect(s.temporal_address), make_brain(s)):
        log.info("Agent worker started (%s replies)", s.ai_mode)
        await asyncio.Event().wait()


async def connect(address: str) -> Client:
    while True:
        try:
            return await Client.connect(address)
        except RuntimeError as error:
            log.info("Waiting for Temporal: %s", str(error)[:100])
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
