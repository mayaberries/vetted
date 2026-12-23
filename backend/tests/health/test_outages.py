"""
What the app does while PostgreSQL is unreachable: it starts, says so, answers
503 where it needs the database, and recovers on its own.
"""
import logging

import asyncpg
import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from databases import Database
from fastapi import FastAPI, status
from httpx import ASGITransport, AsyncClient

from app.api.errors import register_error_handlers
from app.db import tasks

pytestmark = pytest.mark.asyncio

UNAVAILABLE = {"detail": "Service temporarily unavailable."}
# Nothing listens on port 1, so connecting is refused at once.
NOWHERE = "postgresql://postgres:postgres@localhost:1/postgres"


def client_for(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


@pytest_asyncio.fixture
async def app_without_db(app: FastAPI, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tasks, "database_url", lambda: NOWHERE)
    async with LifespanManager(app):
        yield app


@pytest.mark.test_id("HLT-001")
async def test_live_answers_with_the_database_down(app_without_db: FastAPI) -> None:
    async with client_for(app_without_db) as client:
        response = await client.get(app_without_db.url_path_for("health:live"))

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok"}


@pytest.mark.test_id("HLT-002")
async def test_ready_with_the_database_up(app: FastAPI, client: AsyncClient) -> None:
    response = await client.get(app.url_path_for("health:ready"))

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok", "checks": {"postgres": "ok"}}


@pytest.mark.test_id("HLT-003")
async def test_ready_names_the_database_when_its_down(app_without_db: FastAPI) -> None:
    async with client_for(app_without_db) as client:
        response = await client.get(app_without_db.url_path_for("health:ready"))

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {"status": "unavailable", "checks": {"postgres": "unreachable"}}


@pytest.mark.test_id("HLT-004")
async def test_an_outage_is_logged_once(
        app: FastAPI, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(tasks, "database_url", lambda: NOWHERE)
    # alembic's fileConfig disables loggers that already exist.
    monkeypatch.setattr(tasks.logger, "disabled", False)
    with caplog.at_level(logging.INFO, logger=tasks.logger.name):
        async with LifespanManager(app), client_for(app) as client:
            for _ in range(3):
                await client.get(app.url_path_for("health:ready"))

    outages = [r for r in caplog.records if r.name == tasks.logger.name]
    assert [r.levelname for r in outages] == ["WARNING"]


@pytest.mark.test_id("HLT-005")
@pytest.mark.parametrize(
    "route, params",
    (("services:get-service-by-id", {"service_id": "any"}),
     ("clinic-availability:get-availability", {"clinic_id": "any"})),
    ids=("ours", "kalens'"),
)
async def test_a_route_that_needs_the_database_is_503(
        app_without_db: FastAPI, route: str, params: dict
) -> None:
    from app.core.config import JWT_TOKEN_PREFIX
    from app.models.auth.user import UserBase
    from app.services import auth_service

    # A valid token, so the request gets as far as looking its user up.
    token = auth_service.create_access_token_for_user(
        user=UserBase(email="someone@example.com", username="someone")
    )
    async with client_for(app_without_db) as client:
        response = await client.get(
            app_without_db.url_path_for(route, **params),
            headers={"Authorization": f"{JWT_TOKEN_PREFIX} {token}"},
        )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == UNAVAILABLE


@pytest.mark.test_id("HLT-006")
async def test_it_recovers_without_a_restart(app_without_db: FastAPI) -> None:
    url = app_without_db.url_path_for("health:ready")
    async with client_for(app_without_db) as client:
        assert (await client.get(url)).status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        # The same never-connected state, now pointing at a server that answers.
        from app.core.config import DATABASE_URL
        # No `force_rollback`: that mode can't be closed by the lifespan when a
        # request opened it, and nothing is written here.
        app_without_db.state._db = Database(f"{DATABASE_URL}_test", min_size=1, max_size=2)

        assert (await client.get(url)).status_code == status.HTTP_200_OK


@pytest.mark.test_id("HLT-007")
@pytest.mark.parametrize(
    "error",
    (
        asyncpg.ConnectionDoesNotExistError("connection was closed in the middle of operation"),
        asyncpg.AdminShutdownError("terminating connection due to administrator command"),
        asyncpg.CannotConnectNowError("the database system is starting up"),
        ConnectionRefusedError(61, "Connect call failed"),
        OSError("Multiple exceptions: ..."),
    ),
    ids=lambda e: type(e).__name__,
)
async def test_a_dropped_connection_is_503(error: Exception) -> None:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/raise")
    async def raise_it() -> None:
        raise error

    async with client_for(app) as client:
        response = await client.get("/raise")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == UNAVAILABLE
