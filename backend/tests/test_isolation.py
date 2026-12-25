"""The database must keep families apart even if the API code has a bug."""

from uuid import uuid4

import psycopg
import pytest

TABLES = ["families", "members", "invites", "sessions", "messages"]
LATER_TABLES = ["logins", "recipes", "requests", "request_askers", "recordings", "questions", "recipe_versions", "push_subscriptions",
                "ai_calls", "outbox", "cooks", "posts", "ratings", "follows", "saves", "reports"]


def as_family(db, family_id):
    db.execute("SELECT set_config('app.family_id', %s, true)", [str(family_id)])


def make(db):
    family, member = uuid4(), uuid4()
    as_family(db, family)
    db.execute("INSERT INTO families (id, name, agent_name) VALUES (%s, 'F', 'Pip')", [family])
    db.execute("INSERT INTO members (id, family_id, name, relation, language) VALUES (%s, %s, 'A', '', 'English')", [member, family])
    db.execute("INSERT INTO messages (family_id, member_id, sender, body) VALUES (%s, %s, 'member', 'secret')", [family, member])
    for table in ("invites", "sessions"):
        db.execute(f"INSERT INTO {table} (token_hash, family_id, member_id, expires_at) VALUES (%s, %s, %s, now() + interval '1 day')",
                   [f"{table}-{family}", family, member])
    db.commit()
    return family, member


def test_every_table_is_locked(owner_db):
    """Catches a future table added without row security."""
    rows = owner_db.execute("""SELECT relname, relrowsecurity AND relforcerowsecurity FROM pg_class
        WHERE relkind IN ('r', 'p') AND relnamespace = 'public'::regnamespace AND relname <> 'alembic_version'""").fetchall()
    assert {r[0] for r in rows} == set(TABLES + LATER_TABLES), "add new tables to these tests"
    assert [r[0] for r in rows if not r[1]] == []
    role = owner_db.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'pinchlore_app'").fetchone()
    assert role == (False, False)
    owned = owner_db.execute("SELECT count(*) FROM pg_class WHERE relowner = 'pinchlore_app'::regrole").fetchone()
    assert owned == (0,)


@pytest.mark.parametrize("table", TABLES)
def test_only_your_own_rows_are_visible(app_db, table):
    one, _ = make(app_db)
    make(app_db)
    assert app_db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,), "nothing without a family"
    as_family(app_db, one)
    key = "id" if table == "families" else "family_id"
    assert {r[0] for r in app_db.execute(f"SELECT {key} FROM {table}")} == {one}


def test_cannot_write_into_another_family(app_db):
    one, _ = make(app_db)
    two, two_member = make(app_db)
    as_family(app_db, one)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_db.execute("INSERT INTO messages (family_id, member_id, sender, body) VALUES (%s, %s, 'agent', 'x')", [two, two_member])
    app_db.rollback()
    as_family(app_db, one)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        app_db.execute("INSERT INTO messages (family_id, member_id, sender, body) VALUES (%s, %s, 'agent', 'x')", [one, two_member])
    app_db.rollback()
    as_family(app_db, one)
    assert app_db.execute("DELETE FROM sessions WHERE family_id = %s", [two]).rowcount == 0


def test_a_token_shows_only_its_own_row(app_db):
    one, _ = make(app_db)
    make(app_db)
    app_db.execute("SELECT set_config('app.token_hash', %s, true)", [f"sessions-{one}"])
    assert app_db.execute("SELECT family_id FROM sessions").fetchall() == [(one,)]
    assert app_db.execute("SELECT count(*) FROM messages").fetchone() == (0,)
    assert app_db.execute("UPDATE sessions SET expires_at = now()").rowcount == 0
    app_db.commit()
    assert app_db.execute("SELECT count(*) FROM sessions").fetchone() == (0,), "the setting ends with the transaction"


def test_an_email_or_user_id_shows_only_its_own_login(app_db):
    one, member = make(app_db)
    two, _ = make(app_db)
    as_family(app_db, one)
    app_db.execute("""INSERT INTO logins (lookup, also, family_id, member_id, kind, email, user_id, secret)
        VALUES (%s, %s, %s, %s, 'password', 'a@b.c', 'abc', 'x')""", [f"login-{one}", f"also-{one}", one, member])
    app_db.commit()
    as_family(app_db, two)
    assert app_db.execute("SELECT count(*) FROM logins").fetchone() == (0,)
    app_db.commit()
    for name in ("login", "also"):
        app_db.execute("SELECT set_config('app.token_hash', %s, true)", [f"{name}-{one}"])
        assert app_db.execute("SELECT member_id FROM logins").fetchall() == [(member,)]
    assert app_db.execute("DELETE FROM logins").rowcount == 0
    assert app_db.execute("UPDATE logins SET secret = 'y'").rowcount == 0


def test_recipes_stay_in_the_family(app_db):
    one, member = make(app_db)
    two, stranger = make(app_db)
    as_family(app_db, one)
    recipe = app_db.execute("INSERT INTO recipes (family_id, teacher_id, dish) VALUES (%s, %s, 'dal') RETURNING id",
                            [one, member]).fetchone()[0]
    app_db.execute("INSERT INTO recipe_versions (family_id, recipe_id, guide, reason) VALUES (%s, %s, '{}', 'x')", [one, recipe])
    app_db.commit()
    as_family(app_db, two)
    for table in ("recipes", "recipe_versions"):
        assert app_db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
    assert app_db.execute("UPDATE recipes SET dish = 'stolen' WHERE id = %s", [recipe]).rowcount == 0
    assert app_db.execute("DELETE FROM recipes WHERE id = %s", [recipe]).rowcount == 0
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        app_db.execute("INSERT INTO recordings (family_id, member_id, recipe_id, kind, size) VALUES (%s, %s, %s, 'attempt', 1)",
                       [two, stranger, recipe])


def test_only_shared_copies_are_public(app_db):
    one, member = make(app_db)
    two, _ = make(app_db)
    as_family(app_db, one)

    def add(query, *values):
        return app_db.execute(f"INSERT INTO {query} RETURNING id", values).fetchone()[0]

    recipe = add("recipes (family_id, teacher_id, dish) VALUES (%s, %s, 'dal')", one, member)
    cook = add("cooks (family_id, member_id, name) VALUES (%s, %s, 'A')", one, member)
    post = add("posts (family_id, cook_id, recipe_id, guide, version) VALUES (%s, %s, %s, '{}', 1)", one, cook, recipe)
    app_db.execute("INSERT INTO saves (family_id, post_id) VALUES (%s, %s)", [one, post])
    app_db.commit()
    as_family(app_db, two)
    assert app_db.execute("SELECT count(*) FROM posts WHERE id = %s", [post]).fetchone() == (1,)
    for table in ("recipes", "saves", "members"):
        assert app_db.execute(f"SELECT count(*) FROM {table} WHERE family_id = %s", [one]).fetchone() == (0,), table
    assert app_db.execute("UPDATE posts SET guide = '[]' WHERE id = %s", [post]).rowcount == 0
    assert app_db.execute("DELETE FROM posts WHERE id = %s", [post]).rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_db.execute("INSERT INTO ratings (post_id, family_id, cook_id, stars) VALUES (%s, %s, %s, 5)", [post, one, cook])
    app_db.rollback()
    as_family(app_db, one)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_db.execute("UPDATE posts SET hidden_at = NULL WHERE id = %s", [post])


def test_the_relay_sees_ids_and_nothing_else(pg, app_db):
    one, member = make(app_db)
    two, _ = make(app_db)
    as_family(app_db, one)
    app_db.execute("INSERT INTO outbox (family_id, member_id, kind) VALUES (%s, %s, 'push')", [one, member])
    app_db.commit()
    as_family(app_db, one)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_db.execute("INSERT INTO outbox (family_id, kind) VALUES (%s, 'push')", [two])
    with psycopg.connect(**pg, user="pinchlore_relay", password="relay", autocommit=True) as relay:
        assert relay.execute("SELECT count(*) FROM outbox WHERE family_id = %s", [one]).fetchone() == (1,)
        for table in set(TABLES + LATER_TABLES) - {"outbox"}:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                relay.execute(f"SELECT 1 FROM {table}")
        relay.execute("DELETE FROM outbox")
