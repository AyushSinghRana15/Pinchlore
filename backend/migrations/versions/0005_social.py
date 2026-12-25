"""Recipes that someone chose to share with everyone, with ratings, follows, saves and reports.

A shared recipe is a separate copy. The family's own tables stay locked to the family.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

FAMILY = "nullif(current_setting('app.family_id', true), '')::uuid"
OPEN = {"cooks": "true", "posts": "hidden_at IS NULL", "ratings": "hidden_at IS NULL"}
PRIVATE = ("follows", "saves", "reports")


def upgrade() -> None:
    op.execute("""
    -- The name someone chose for the public side. Nothing else about them is public.
    CREATE TABLE cooks (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        member_id uuid NOT NULL UNIQUE,
        name text NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
        seen_at timestamptz NOT NULL DEFAULT now(),   -- when they last looked at their ratings
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE,
        UNIQUE (family_id, id)
    );
    CREATE TABLE posts (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        family_id uuid NOT NULL,
        cook_id uuid NOT NULL,
        recipe_id uuid NOT NULL UNIQUE,
        guide jsonb NOT NULL,                         -- a copy, so later family changes don't become public by themselves
        version bigint NOT NULL,
        picture uuid,
        video uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        hidden_at timestamptz,
        FOREIGN KEY (family_id, cook_id) REFERENCES cooks (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, recipe_id) REFERENCES recipes (family_id, id) ON DELETE CASCADE,
        FOREIGN KEY (family_id, picture) REFERENCES recordings (family_id, id) ON DELETE SET NULL (picture),
        FOREIGN KEY (family_id, video) REFERENCES recordings (family_id, id) ON DELETE SET NULL (video)
    );
    CREATE INDEX ON posts (created_at DESC);
    CREATE INDEX ON posts (cook_id);
    CREATE TABLE ratings (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        post_id uuid NOT NULL REFERENCES posts ON DELETE CASCADE,
        family_id uuid NOT NULL,
        cook_id uuid NOT NULL,
        stars smallint NOT NULL CHECK (stars BETWEEN 1 AND 5),
        body text NOT NULL DEFAULT '' CHECK (length(body) <= 500),
        created_at timestamptz NOT NULL DEFAULT now(),
        hidden_at timestamptz,
        FOREIGN KEY (family_id, cook_id) REFERENCES cooks (family_id, id) ON DELETE CASCADE,
        UNIQUE (post_id, cook_id)
    );
    CREATE TABLE follows (
        family_id uuid NOT NULL,
        member_id uuid NOT NULL,
        cook_id uuid NOT NULL REFERENCES cooks ON DELETE CASCADE,
        PRIMARY KEY (member_id, cook_id),
        FOREIGN KEY (family_id, member_id) REFERENCES members (family_id, id) ON DELETE CASCADE
    );
    CREATE TABLE saves (                              -- the family's shelf of other people's recipes
        family_id uuid NOT NULL REFERENCES families ON DELETE CASCADE,
        post_id uuid NOT NULL REFERENCES posts ON DELETE CASCADE,
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (family_id, post_id)
    );
    CREATE TABLE reports (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        family_id uuid NOT NULL REFERENCES families ON DELETE CASCADE,
        post_id uuid NOT NULL REFERENCES posts ON DELETE CASCADE,
        rating_id uuid REFERENCES ratings ON DELETE CASCADE,   -- empty when the recipe itself is reported
        reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 300),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE NULLS NOT DISTINCT (family_id, post_id, rating_id)
    );

    -- Three different families are enough to hide something until whoever runs the server has looked.
    -- No family may see another's reports, so this runs with the rights of the database owner.
    CREATE FUNCTION hide_reported() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    BEGIN
        IF (SELECT count(*) FROM reports WHERE post_id = NEW.post_id AND rating_id IS NOT DISTINCT FROM NEW.rating_id) >= 3 THEN
            IF NEW.rating_id IS NULL THEN
                UPDATE posts SET hidden_at = coalesce(hidden_at, now()) WHERE id = NEW.post_id;
            ELSE
                UPDATE ratings SET hidden_at = coalesce(hidden_at, now()) WHERE id = NEW.rating_id;
            END IF;
        END IF;
        RETURN NULL;
    END $$;
    REVOKE ALL ON FUNCTION hide_reported() FROM PUBLIC;
    CREATE TRIGGER hide_reported AFTER INSERT ON reports FOR EACH ROW EXECUTE FUNCTION hide_reported();

    GRANT SELECT, INSERT, DELETE ON cooks, posts, ratings, follows, saves, reports TO pinchlore_app;
    GRANT UPDATE (name, seen_at) ON cooks TO pinchlore_app;
    -- Not hidden_at: only the server's operator can show something again.
    GRANT UPDATE (guide, version, picture, video) ON posts TO pinchlore_app;
    GRANT UPDATE (stars, body, created_at) ON ratings TO pinchlore_app;
    """)
    for table in (*OPEN, *PRIVATE):
        op.execute(f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY one_family ON {table} USING (family_id = {FAMILY}) WITH CHECK (family_id = {FAMILY});
        """)
    for table, when in OPEN.items():
        op.execute(f"CREATE POLICY everyone_reads ON {table} FOR SELECT USING ({when})")


def downgrade() -> None:
    op.execute("DROP TABLE reports, saves, follows, ratings, posts, cooks; DROP FUNCTION hide_reported")
