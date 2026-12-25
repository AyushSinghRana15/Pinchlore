"""Recipes, requests, questions, recordings, notifications, AI costs and the outbox."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FAMILY = "nullif(current_setting('app.family_id', true), '')::uuid"
TABLES = (
    "recipes", "requests", "request_askers", "recordings", "questions", "recipe_versions", "push_subscriptions", "ai_calls",
)


def upgrade() -> None:
    op.execute("""
    ALTER TABLE members ADD timezone text NOT NULL DEFAULT 'UTC', ADD video_consent_at timestamptz;
    GRANT UPDATE (timezone, video_consent_at) ON members TO pinchlore_app;

    CREATE TABLE recipes (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        teacher_id uuid NOT NULL,
        dish text NOT NULL CHECK (length(dish) BETWEEN 1 AND 120),
        notes text NOT NULL DEFAULT '',      -- what the teacher typed instead of filming
        published_at timestamptz,            -- until then, only the teacher can see it
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, teacher_id) REFERENCES members (family_id, id) ON DELETE CASCADE,
        UNIQUE (family_id, id)
    );
    CREATE UNIQUE INDEX one_recipe_per_dish ON recipes (teacher_id, lower(dish));

    CREATE TABLE recordings (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        recipe_id uuid,
        kind text NOT NULL CHECK (kind IN ('lesson', 'attempt', 'voice')),
        state text NOT NULL DEFAULT 'uploading' CHECK (state IN ('uploading', 'uploaded', 'ready', 'failed')),
        size bigint NOT NULL CHECK (size > 0),
        received bigint NOT NULL DEFAULT 0 CHECK (received BETWEEN 0 AND size),
        seconds real,
        transcript jsonb NOT NULL DEFAULT '[]',
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE,
        UNIQUE (family_id, id)
    );

    CREATE TABLE requests (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        recipe_id uuid NOT NULL,
        teacher_id uuid NOT NULL,
        kind text NOT NULL CHECK (kind IN ('recipe', 'question')),
        state text NOT NULL DEFAULT 'queued' CHECK (state IN
            ('queued', 'waiting_video', 'processing', 'studying', 'asking', 'done', 'declined', 'expired')),
        created_at timestamptz NOT NULL DEFAULT now(),
        closed_at timestamptz,
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, teacher_id) REFERENCES members (family_id, id) ON DELETE CASCADE,
        UNIQUE (family_id, id)
    );
    -- A relative only ever has one thing asked of them at a time.
    CREATE UNIQUE INDEX one_open_request ON requests (teacher_id)
        WHERE state IN ('waiting_video', 'processing', 'studying', 'asking');
    CREATE UNIQUE INDEX one_recipe_request ON requests (recipe_id)
        WHERE kind = 'recipe' AND state NOT IN ('done', 'declined', 'expired');

    CREATE TABLE request_askers (
        request_id uuid NOT NULL,
        member_id uuid NOT NULL,
        family_id uuid NOT NULL,
        PRIMARY KEY (request_id, member_id),
        FOREIGN KEY (family_id, request_id) REFERENCES requests (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );

    CREATE TABLE questions (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        recipe_id uuid NOT NULL,
        request_id uuid NOT NULL,
        body text NOT NULL,
        asked_by uuid,                        -- empty when the agent thought of it
        attempt_id uuid,                      -- set when it came from someone's own try
        attempt_seconds real,
        lesson_seconds real,
        answer text,
        skipped boolean NOT NULL DEFAULT false,
        sent_at timestamptz,
        answered_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, request_id) REFERENCES requests (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, asked_by) REFERENCES members (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, attempt_id) REFERENCES recordings (family_id, id) ON DELETE CASCADE,
        UNIQUE (family_id, id)
    );
    CREATE INDEX ON questions (recipe_id);
    CREATE INDEX ON questions (request_id);

    CREATE TABLE recipe_versions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        family_id uuid NOT NULL,
        recipe_id uuid NOT NULL,
        guide jsonb NOT NULL,
        reason text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE
    );
    CREATE INDEX ON recipe_versions (recipe_id, id);

    CREATE TABLE push_subscriptions (
        endpoint text PRIMARY KEY CHECK (length(endpoint) <= 1000),
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        p256dh text NOT NULL,
        auth text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );

    -- Costs and outcomes only, never what was said.
    CREATE TABLE ai_calls (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        family_id uuid NOT NULL REFERENCES families ON DELETE CASCADE,
        recipe_id uuid,
        kind text NOT NULL,
        model text NOT NULL,
        tokens_in integer NOT NULL DEFAULT 0,
        tokens_out integer NOT NULL DEFAULT 0,
        cost_usd numeric(12, 8) NOT NULL DEFAULT 0,
        ms integer NOT NULL DEFAULT 0,
        outcome text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE SET NULL (recipe_id)
    );
    CREATE INDEX ON ai_calls (family_id, created_at);

    ALTER TABLE messages
        ADD recipe_id uuid,
        ADD recording_id uuid,                -- a voice message
        ADD question_id uuid,                 -- lets the screen show both clips
        ADD card boolean NOT NULL DEFAULT false,
        ADD handled_at timestamptz,
        ADD FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE,
        ADD FOREIGN KEY (family_id, recording_id) REFERENCES recordings (family_id, id) ON DELETE SET NULL (recording_id),
        ADD FOREIGN KEY (family_id, question_id) REFERENCES questions (family_id, id) ON DELETE SET NULL (question_id);
    UPDATE messages SET handled_at = now() WHERE sender = 'member';
    CREATE INDEX to_handle ON messages (member_id, id) WHERE sender = 'member' AND handled_at IS NULL;
    GRANT UPDATE (handled_at, body) ON messages TO pinchlore_app;

    GRANT SELECT, INSERT, UPDATE, DELETE ON recipes, requests, request_askers, recordings, questions,
        push_subscriptions TO pinchlore_app;
    GRANT SELECT, INSERT ON recipe_versions, ai_calls TO pinchlore_app;

    -- Written in the same transaction as the change it announces, so nothing is lost if Temporal is down.
    -- It holds IDs only. The relay role can read this table and nothing else.
    CREATE TABLE outbox (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        family_id uuid NOT NULL,
        member_id uuid,
        kind text NOT NULL CHECK (kind IN ('message', 'request', 'reply', 'push', 'attempt', 'remove')),
        ref text NOT NULL DEFAULT '',
        trace text NOT NULL DEFAULT '',
        created_at timestamptz NOT NULL DEFAULT now()
    );
    GRANT USAGE ON SCHEMA public TO pinchlore_relay;
    GRANT INSERT ON outbox TO pinchlore_app;
    GRANT SELECT, DELETE ON outbox TO pinchlore_relay;
    ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
    ALTER TABLE outbox FORCE ROW LEVEL SECURITY;
    CREATE POLICY relay ON outbox TO pinchlore_relay USING (true);
    """)
    op.execute(f"CREATE POLICY own_family ON outbox FOR INSERT TO pinchlore_app WITH CHECK (family_id = {FAMILY})")
    for table in TABLES:
        op.execute(f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY one_family ON {table} USING (family_id = {FAMILY}) WITH CHECK (family_id = {FAMILY});
        """)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup instead: this would delete recipes.")
