"""The database must keep families apart even if the API code has a bug."""

from uuid import uuid4

import psycopg
import pytest

TABLES = ["families", "members", "invites", "sessions", "messages"]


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
    assert {r[0] for r in rows} >= set(TABLES)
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
