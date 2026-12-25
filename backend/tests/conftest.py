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
def pg() -> Iterator[dict]:
    with PostgresContainer("postgres:18-alpine", username="postgres", password="owner", dbname="pinchlore") as c:
        env = {
            "DB_HOST": c.get_container_host_ip(), "DB_PORT": str(c.get_exposed_port(5432)),
            "DB_OWNER_PASSWORD": "owner", "DB_APP_PASSWORD": "it's a test", "PUBLIC_URL": ORIGIN,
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
    from app import main

    main.HEARTBEAT = 0.3
    main.FAMILIES_PER_HOUR = 1000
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
