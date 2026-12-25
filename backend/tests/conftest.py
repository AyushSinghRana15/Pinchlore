import asyncio
import os
import socket
import threading
import time
from collections.abc import Iterator

import httpx
import psycopg
import pytest
import uvicorn
from testcontainers.community.postgres import PostgresContainer

ORIGIN = "http://pinchlore.test"


@pytest.fixture(scope="session")
def pg(tmp_path_factory) -> Iterator[dict]:
    with PostgresContainer("postgres:18-alpine", username="postgres", password="owner", dbname="pinchlore") as c:
        env = {
            "DB_HOST": c.get_container_host_ip(), "DB_PORT": str(c.get_exposed_port(5432)),
            "DB_OWNER_PASSWORD": "owner", "DB_APP_PASSWORD": "it's a test", "DB_RELAY_PASSWORD": "relay", "PUBLIC_URL": ORIGIN,
            "MEDIA_ROOT": str(tmp_path_factory.mktemp("media")),
        }
        os.environ.update(env)
        from app.config import settings
        from app.migrate import migrate

        settings.cache_clear()
        migrate(settings())
        migrate(settings())  # running it again must be harmless
        yield {"host": env["DB_HOST"], "port": env["DB_PORT"], "dbname": "pinchlore"}


@pytest.fixture
def app_db(pg) -> Iterator[psycopg.Connection]:
    from app.db import APP_ROLE

    with psycopg.connect(**pg, user=APP_ROLE, password="it's a test") as conn:
        yield conn


@pytest.fixture
def owner_db(pg) -> Iterator[psycopg.Connection]:
    with psycopg.connect(**pg, user="postgres", password="owner", autocommit=True) as conn:
        yield conn


@pytest.fixture(scope="session")
def server(pg) -> Iterator[str]:
    from app import accounts, main

    main.HEARTBEAT = 0.3
    main.FAMILIES_PER_HOUR = accounts.TRIES_PER_ADDRESS = 1000
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(main.app, port=port, log_level="warning", timeout_graceful_shutdown=1))
    thread = threading.Thread(target=srv.run)
    thread.start()
    while not srv.started and thread.is_alive():
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join()


class Agents:
    """A real worker and relay, with a Temporal test server that can skip through days."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.ready, self.stopping = threading.Event(), asyncio.Event()
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        assert self.ready.wait(90) and not self.error, self.error

    def _run(self) -> None:
        try:
            self.loop.run_until_complete(self._serve())
        except BaseException as error:
            self.error = error
            self.ready.set()
            raise

    async def _serve(self) -> None:
        from temporalio.testing import WorkflowEnvironment

        from app.brain import ScriptedBrain, ScriptedSpeech
        from app.config import settings
        from app.db import Database
        from app.worker import agent_worker, media_worker

        s = settings()
        db = Database(s)
        self.brain, self.speech = ScriptedBrain(), ScriptedSpeech()
        async with await WorkflowEnvironment.start_time_skipping() as self.env:
            client = self.env.client
            async with agent_worker(s, client, db, self.brain), media_worker(s, client, db, self.brain, self.speech):
                self.ready.set()
                await self.stopping.wait()

    def skip(self, **time: float) -> None:
        from datetime import timedelta

        asyncio.run_coroutine_threadsafe(self.env.sleep(timedelta(**time)), self.loop).result(60)

    def histories(self, member_id: str) -> str:
        """Everything Temporal remembers about requests to this member, with payloads decoded."""
        import base64
        import re

        async def read() -> str:
            found = ""
            async for w in self._ids(member_id):
                found += (await self.env.client.get_workflow_handle(w).fetch_history()).to_json()
            return found

        raw = asyncio.run_coroutine_threadsafe(read(), self.loop).result(30)
        packed = re.findall(r'"data": ?"([A-Za-z0-9+/=]+)"', raw)
        return raw + " ".join(base64.b64decode(p).decode(errors="ignore") for p in packed)

    async def _ids(self, member_id: str):
        inbox = f"inbox-{member_id}"
        history = await self.env.client.get_workflow_handle(inbox).fetch_history()
        yield inbox
        yield f"chat-{member_id}"
        for e in history.events:
            if e.HasField("child_workflow_execution_started_event_attributes"):
                yield e.child_workflow_execution_started_event_attributes.workflow_execution.workflow_id

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.stopping.set)
        self.thread.join(20)


@pytest.fixture(scope="session")
def agents(server) -> Iterator[Agents]:
    a = Agents()
    yield a
    a.stop()


@pytest.fixture
def browser(server):
    """Makes separate browsers, each with its own cookies."""
    clients = []

    def make() -> httpx.Client:
        clients.append(httpx.Client(base_url=server, headers={"origin": ORIGIN}, timeout=10))
        return clients[-1]

    yield make
    for c in clients:
        c.close()


@pytest.fixture
def family(browser):
    """Creates a family: the organiser's browser and a function that adds a signed-in member."""

    def make(name: str):
        organiser = browser()
        r = organiser.post("/api/families", json={"family_name": name, "you": {"name": "Ravi", "relation": "Grandson"}})
        assert r.status_code == 201, r.text

        def add(who: str) -> httpx.Client:
            invite = organiser.post("/api/members", json={"name": who, "relation": "Relative"}).json()
            person = browser()
            assert person.post("/api/invites/accept", json={"token": invite["link"].split("#")[1]}).status_code == 204
            return person

        return organiser, add

    return make
