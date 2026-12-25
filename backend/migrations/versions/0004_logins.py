"""Passwords and Google accounts, each belonging to one member, and what organisers may change."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

FAMILY = "nullif(current_setting('app.family_id', true), '')::uuid"
TOKEN = "nullif(current_setting('app.token_hash', true), '')"  # noqa: S105


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE logins (
        lookup text PRIMARY KEY,             -- a hash of the email address, or of Google's ID for the person
        also text UNIQUE,                    -- a hash of the user ID, a second name for the same password
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        kind text NOT NULL CHECK (kind IN ('password', 'google')),
        email text NOT NULL CHECK (length(email) BETWEEN 3 AND 254),
        user_id text,
        secret text,                         -- the password, as an Argon2 hash
        created_at timestamptz NOT NULL DEFAULT now(),
        CHECK ((kind = 'password') = (secret IS NOT NULL)),
        CHECK ((also IS NULL) = (user_id IS NULL)),
        UNIQUE (member_id, kind),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );
    ALTER TABLE logins ENABLE ROW LEVEL SECURITY;
    ALTER TABLE logins FORCE ROW LEVEL SECURITY;
    CREATE POLICY one_family ON logins USING (family_id = {FAMILY}) WITH CHECK (family_id = {FAMILY});
    -- Before sign-in the family is unknown. Knowing the exact email or user ID reveals its own row and nothing else.
    CREATE POLICY own_lookup ON logins FOR SELECT USING ({TOKEN} IN (lookup, also));
    GRANT SELECT, INSERT, UPDATE, DELETE ON logins TO pinchlore_app;

    ALTER TABLE sessions ADD opened_with text NOT NULL DEFAULT 'invite'
        CHECK (opened_with IN ('start', 'invite', 'password', 'google'));
    GRANT UPDATE (name, agent_name) ON families TO pinchlore_app;
    GRANT UPDATE (name, relation, language, organiser) ON members TO pinchlore_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE logins; ALTER TABLE sessions DROP opened_with")
