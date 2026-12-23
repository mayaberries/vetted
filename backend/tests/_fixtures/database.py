import os
import warnings
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, AsyncIterator

import alembic
import pytest_asyncio
from alembic.config import Config
from asgi_lifespan import LifespanManager
from databases import Database
from fastapi import FastAPI


def url_of_test_database() -> str:
    from app.core.config import DATABASE_URL
    return f"{DATABASE_URL}_test"


@pytest_asyncio.fixture(scope="session")
def apply_migrations():
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    os.environ["TESTING"] = "1"
    config = Config("alembic.ini")
    alembic.command.upgrade(config, "head")

    # The chain above already created kalens' tables; this only records
    # that, the same as `make upgrade-db`. kalens' env.py doesn't know about
    # the _test suffix our env.py adds, so it gets the URL spelled out.
    kalens_config = Config("alembic.ini", ini_section="kalens")
    kalens_config.set_main_option("sqlalchemy.url", url_of_test_database().replace("%", "%%"))
    alembic.command.stamp(kalens_config, "head")
    yield
    alembic.command.stamp(kalens_config, "base")
    alembic.command.downgrade(config, "base")


@pytest_asyncio.fixture
def app(apply_migrations: None) -> FastAPI:
    from app.api.server import get_application
    return get_application()


@pytest_asyncio.fixture
async def initialized_app(app: FastAPI) -> AsyncGenerator[FastAPI, Any]:
    """
    Runs the app's startup/shutdown handlers (app/core/tasks.py) -- this is
    what actually populates app.state._db, not the bare `app` fixture
    above. `db` and `client` both depend on this now (instead of `client`
    being the only thing that ever started the lifespan), so requesting
    either one alone is enough to get a working database connection.
    pytest caches this fixture per test, so even though both `db` and
    `client` request it, LifespanManager(app) is only ever entered once --
    connect_to_db() (app/db/tasks.py) assigns a fresh Database to
    app.state._db on every call, so entering it twice per test would leak
    a connection pool and silently replace the first one.
    """
    async with LifespanManager(app):
        yield app


@pytest_asyncio.fixture
def db(initialized_app: FastAPI) -> Database:
    return initialized_app.state._db


async def _truncate_everything(db: Database) -> None:
    """Every table except Alembic's version tables: the schema stays migrated."""
    tables = await db.fetch_all(
        "SELECT quote_ident(tablename) AS name FROM pg_tables "
        "WHERE schemaname = 'public' AND tablename NOT LIKE '%alembic_version'"
    )
    names = ", ".join(t["name"] for t in tables)
    await db.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")


@asynccontextmanager
async def committing_database() -> AsyncIterator[Database]:
    async with Database(url_of_test_database(), min_size=2, max_size=10) as db:
        try:
            yield db
        finally:
            await _truncate_everything(db)


@pytest_asyncio.fixture
async def committing_db(apply_migrations: None) -> AsyncIterator[Database]:
    """
    A `Database` that commits, for races. The app's `db` has
    `force_rollback`, so every query in a test shares one connection and
    `asyncio.gather` can't race. Here each task gets its own connection.
    Mark the test `@pytest.mark.commits` and build what it tests with this,
    not with `db`.
    """
    async with committing_database() as db:
        yield db
