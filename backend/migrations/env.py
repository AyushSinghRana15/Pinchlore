from alembic import context
from sqlalchemy import create_engine, pool

from app.config import settings
from app.db import owner_url

s = context.config.attributes.get("settings") or settings()
with create_engine(owner_url(s), poolclass=pool.NullPool).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
