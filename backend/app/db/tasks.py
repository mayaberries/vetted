import asyncio
import logging
import os

from databases import Database
from fastapi import FastAPI

from app.core.config import DATABASE_URL

logger = logging.getLogger(__name__)

# Seconds to wait for a new connection. asyncpg's own default is a minute,
# which would hang every request while the server's host doesn't answer.
CONNECT_TIMEOUT = 5


def is_testing() -> bool:
    return bool(os.environ.get("TESTING"))


def database_url() -> str:
    return f"{DATABASE_URL}_test" if is_testing() else str(DATABASE_URL)


async def connect_to_db(app: FastAPI) -> None:
    """
    Always leaves a `Database` on app.state._db, connected or not: the app has
    to start, and /health/live has to answer, while PostgreSQL is down.
    `try_connect` is what opens it later, from the first request that needs it.
    """
    app.state._db = Database(
        database_url(), min_size=2, max_size=10, timeout=CONNECT_TIMEOUT, force_rollback=is_testing()
    )
    app.state._db_connecting = asyncio.Lock()
    app.state._db_reachable = True
    await try_connect(app)


async def try_connect(app: FastAPI) -> bool:
    """Connects if it isn't yet. Never raises. Logs when the database becomes
    unreachable and when it's back, not on every request in between."""
    if app.state._db.is_connected:
        return True
    # One request at a time: two concurrent connect() calls would each open a
    # pool, and the first one would leak.
    async with app.state._db_connecting:
        try:
            await app.state._db.connect()  # returns at once if another request just did it
        except Exception:
            if app.state._db_reachable:
                logger.warning("PostgreSQL unreachable", exc_info=True)
            app.state._db_reachable = False
            return False
        if not app.state._db_reachable:
            logger.info("PostgreSQL reachable again")
        app.state._db_reachable = True
        return True


async def ping(app: FastAPI) -> bool:
    """Whether a query works right now, which an open pool doesn't promise."""
    if not await try_connect(app):
        return False
    try:
        await app.state._db.execute("SELECT 1")
    except Exception:
        return False
    return True


async def close_db_connection(app: FastAPI) -> None:
    try:
        if app.state._db.is_connected:
            await app.state._db.disconnect()
    except Exception:
        logger.warning("Closing the PostgreSQL connection failed", exc_info=True)
