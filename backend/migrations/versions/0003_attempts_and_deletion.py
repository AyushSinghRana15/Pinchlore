"""Differences found in someone's own try, and letting families delete what they own."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE recordings ADD differences jsonb;   -- empty until an attempt has been compared
    ALTER TABLE recipe_versions ADD edited_by uuid; -- set when the teacher changed it by hand
    GRANT DELETE ON families, members TO pinchlore_app;
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE recordings DROP differences; ALTER TABLE recipe_versions DROP edited_by")
