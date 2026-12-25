"""Families, members, invites, sessions and messages, each locked to one family."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

FAMILY = "nullif(current_setting('app.family_id', true), '')::uuid"
TOKEN = "nullif(current_setting('app.token_hash', true), '')"  # noqa: S105


def upgrade() -> None:
    op.execute("""
    CREATE TABLE families (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
        agent_name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    -- References below include family_id, so a row can never point into another family.
    CREATE TABLE members (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL REFERENCES families ON DELETE CASCADE,
        name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
        relation text NOT NULL CHECK (length(relation) <= 80),
        language text NOT NULL CHECK (length(language) BETWEEN 1 AND 40),
        organiser boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (family_id, id)
    );
    CREATE TABLE invites (
        token_hash text PRIMARY KEY,
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        expires_at timestamptz NOT NULL,
        used_at timestamptz,
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );
    CREATE TABLE sessions (
        token_hash text PRIMARY KEY,
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        expires_at timestamptz NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );
    CREATE TABLE messages (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        sender text NOT NULL CHECK (sender IN ('member', 'agent')),
        body text NOT NULL CHECK (length(body) BETWEEN 1 AND 8000),
        client_id uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE,
        UNIQUE (member_id, client_id)
    );
    CREATE INDEX ON invites (family_id, member_id);
    CREATE INDEX ON sessions (family_id, member_id);
    CREATE INDEX ON messages (family_id, member_id, id);
    GRANT USAGE ON SCHEMA public TO pinchlore_app;
    GRANT SELECT, INSERT ON families, members, messages TO pinchlore_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON invites, sessions TO pinchlore_app;
    """)
    for table in ("families", "members", "invites", "sessions", "messages"):
        key = "id" if table == "families" else "family_id"
        op.execute(f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY one_family ON {table} USING ({key} = {FAMILY}) WITH CHECK ({key} = {FAMILY});
        """)
    # Before sign-in the family is unknown. Holding a token reveals its own row and nothing else.
    for table in ("invites", "sessions"):
        op.execute(f"CREATE POLICY own_token ON {table} FOR SELECT USING (token_hash = {TOKEN})")


def downgrade() -> None:
    op.execute("DROP TABLE messages, sessions, invites, members, families")
