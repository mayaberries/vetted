"""
How this suite keeps tests apart: each one is rolled back, data comes from
factories, auth is per request, and the few tests that need real concurrency
commit through `committing_db`, which cleans up after itself.
"""
import asyncio

import pytest
from asgi_lifespan import LifespanManager
from databases import Database
from fastapi import FastAPI, HTTPException, status
from httpx import AsyncClient

from app.db.repositories.users import UsersRepository
from app.models.auth.user import UserCreate
from tests._fixtures.database import committing_database, url_of_test_database
from tests._fixtures.users import auth_headers, make_user

pytestmark = pytest.mark.asyncio


async def committed_emails() -> list[str]:
    """What another connection sees, i.e. only what was really committed."""
    async with Database(url_of_test_database()) as outside:
        return [r["email"] for r in await outside.fetch_all("SELECT email FROM users")]


@pytest.mark.test_id("PLT-008")
async def test_what_a_test_writes_is_rolled_back(app: FastAPI) -> None:
    # Enters its own lifespan rather than using `db`, to look at the database
    # after the point where a test's writes should be gone.
    async with LifespanManager(app):
        user = await make_user(app.state._db)
        assert await UsersRepository(app.state._db).get_user_by_email(email=user.email)

    assert user.email not in await committed_emails()


@pytest.mark.test_id("PLT-009")
async def test_a_factory_always_creates(db: Database) -> None:
    first, second = await make_user(db), await make_user(db)
    assert first.id != second.id

    # Asking for an email that's taken is an error, never the existing user.
    with pytest.raises(HTTPException):
        await make_user(db, email=first.email)


@pytest.mark.test_id("PLT-010")
async def test_each_request_is_sent_as_its_own_user(
        app: FastAPI, client: AsyncClient, db: Database
) -> None:
    one, two = await make_user(db), await make_user(db)
    url = app.url_path_for("users:get-current-user")

    # Both headers exist before either request: the shared client used to send
    # everything as whichever user was authorized last.
    as_one, as_two = auth_headers(one), auth_headers(two)

    assert (await client.get(url, headers=as_one)).json()["id"] == one.id
    assert (await client.get(url, headers=as_two)).json()["id"] == two.id
    assert (await client.get(url)).status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.commits
@pytest.mark.test_id("PLT-011")
async def test_committing_db_gives_concurrent_tasks_their_own_connection(
        committing_db: Database,
) -> None:
    """Under `force_rollback` both tasks would share one connection, and a
    race test would pass without anything having raced."""
    both_inside = asyncio.Barrier(2)

    async def backend_pid() -> int:
        async with committing_db.transaction():
            pid = await committing_db.fetch_val("SELECT pg_backend_pid()")
            # Neither transaction can end until both are open.
            await asyncio.wait_for(both_inside.wait(), timeout=5)
            return pid

    first, second = await asyncio.gather(backend_pid(), backend_pid())
    assert first != second


@pytest.mark.commits
@pytest.mark.test_id("PLT-012")
async def test_committing_db_leaves_nothing_behind(apply_migrations: None) -> None:
    async with committing_database() as db:
        user = await make_user(db)
        assert user.email in await committed_emails()

    assert await committed_emails() == []
    async with Database(url_of_test_database()) as outside:
        # Alembic's own table isn't test data: the schema stays migrated.
        assert await outside.fetch_val("SELECT count(*) FROM alembic_version") == 1


@pytest.mark.commits
@pytest.mark.test_id("PLT-013")
async def test_only_one_of_two_concurrent_bootstraps_makes_a_superuser(
        committing_db: Database,
) -> None:
    """`ix_users_single_superuser` settles it when both requests find no
    superuser yet; the loser gets the 403 a later request would."""
    results = await asyncio.gather(
        *(
            UsersRepository(committing_db).bootstrap_first_superuser(
                new_user=UserCreate(
                    email=f"root-{n}@example.com", username=f"root_{n}", password="correct-horse"
                )
            )
            for n in range(2)
        ),
        return_exceptions=True,
    )

    refused = [r for r in results if isinstance(r, HTTPException)]
    assert [r.status_code for r in refused] == [status.HTTP_403_FORBIDDEN]
    assert await committing_db.fetch_val("SELECT count(*) FROM users WHERE is_superuser") == 1
