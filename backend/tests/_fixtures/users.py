from typing import Any, Dict, List
from uuid import uuid4

import pytest_asyncio
from databases import Database

from app.core.config import JWT_TOKEN_PREFIX, SECRET_KEY
from app.db.repositories.clinics import ClinicsRepository
from app.db.repositories.users import UsersRepository
from app.models.auth.user import UserCreate, UserInDB, UserRole
from app.models.clinics.clinic import ClinicCreate
from app.services import auth_service

# Every factory-made user's password, for the tests that log in with one.
PASSWORD = "correct-horse"


def auth_headers(user: UserInDB) -> Dict[str, str]:
    """The headers that send one request as `user`. Per request, never set on
    the shared client: that would send every later request as them too."""
    token = auth_service.create_access_token_for_user(user=user, secret_key=str(SECRET_KEY))
    return {"Authorization": f"{JWT_TOKEN_PREFIX} {token}"}


async def make_user(
        db: Database, *, role: UserRole = UserRole.client, **overrides: Any
) -> UserInDB:
    """Always creates, with unique values: an email that's taken is an error,
    not a way to get the user that has it."""
    tag = uuid4().hex[:10]
    values = {
        "email": f"user-{tag}@example.com",
        "username": f"user_{tag}",
        "password": PASSWORD,
        **overrides,
    }
    return await UsersRepository(db).register_new_user(new_user=UserCreate(**values), role=role)


async def make_clinic_admin(db: Database, **overrides: Any) -> UserInDB:
    """A clinic_admin and the clinic they run (`.clinic_id`)."""
    user = await make_user(db, role=UserRole.clinic_admin, **overrides)
    await ClinicsRepository(db).create_clinic_for_admin(
        new_clinic=ClinicCreate(name=f"Clinic {uuid4().hex[:10]}"), requesting_user=user
    )
    return await UsersRepository(db).get_user_by_id(user_id=user.id)


async def make_clinic_aux(db: Database, *, clinic_id: str, **overrides: Any) -> UserInDB:
    user = await make_user(db, role=UserRole.clinic_aux, **overrides)
    await ClinicsRepository(db).join_clinic_as_staff(clinic_id=clinic_id, requesting_user=user)
    return await UsersRepository(db).get_user_by_id(user_id=user.id)


# The actors most tests need. Each is a fresh user per test; a test that needs
# another one calls a factory.


@pytest_asyncio.fixture
async def user_clinic_a_admin(db: Database) -> UserInDB:
    return await make_clinic_admin(db)


@pytest_asyncio.fixture
async def user_clinic_a_aux(db: Database, user_clinic_a_admin: UserInDB) -> UserInDB:
    return await make_clinic_aux(db, clinic_id=user_clinic_a_admin.clinic_id)


@pytest_asyncio.fixture
async def user_clinic_b_admin(db: Database) -> UserInDB:
    return await make_clinic_admin(db)


@pytest_asyncio.fixture
async def user_clinic_b_aux(db: Database, user_clinic_b_admin: UserInDB) -> UserInDB:
    return await make_clinic_aux(db, clinic_id=user_clinic_b_admin.clinic_id)


@pytest_asyncio.fixture
async def user_client_one(db: Database) -> UserInDB:
    return await make_user(db)


@pytest_asyncio.fixture
async def user_client_two(db: Database) -> UserInDB:
    return await make_user(db)


@pytest_asyncio.fixture
async def user_client_three(db: Database) -> UserInDB:
    return await make_user(db)


@pytest_asyncio.fixture
async def user_client_four(db: Database) -> UserInDB:
    return await make_user(db)


@pytest_asyncio.fixture
async def clinic_a_staff(
        user_clinic_a_admin: UserInDB, user_clinic_a_aux: UserInDB
) -> List[UserInDB]:
    return [user_clinic_a_admin, user_clinic_a_aux]


@pytest_asyncio.fixture
async def clinic_b_staff(
        user_clinic_b_admin: UserInDB, user_clinic_b_aux: UserInDB
) -> List[UserInDB]:
    return [user_clinic_b_admin, user_clinic_b_aux]


@pytest_asyncio.fixture
async def test_client_list(
        user_client_one: UserInDB,
        user_client_two: UserInDB,
        user_client_three: UserInDB,
        user_client_four: UserInDB,
) -> List[UserInDB]:
    return [user_client_one, user_client_two, user_client_three, user_client_four]
