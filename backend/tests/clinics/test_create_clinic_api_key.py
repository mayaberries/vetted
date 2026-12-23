import pytest
from fastapi import FastAPI, status
from httpx import AsyncClient

from app.models.auth.user import UserInDB
from tests._fixtures.users import auth_headers

pytestmark = pytest.mark.asyncio


class TestCreateClinicAPIKey:
    async def test_admin_can_create_key_for_own_clinic(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"label": "Main website widget"},
            headers=auth_headers(user_clinic_a_admin),
        )
        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert body["public_key"].startswith("pk_live_")
        assert body["label"] == "Main website widget"
        assert body["is_active"] is True
        assert body["clinic_id"] == user_clinic_a_admin.clinic_id

    async def test_key_defaults_to_live_environment(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={},
            headers=auth_headers(user_clinic_a_admin),
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["environment"] == "live"

    async def test_test_environment_key_has_correct_prefix(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"environment": "test"},
            headers=auth_headers(user_clinic_a_admin),
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["public_key"].startswith("pk_test_")

    async def test_admin_cannot_create_key_for_other_clinic(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB, user_clinic_b_admin: UserInDB
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_b_admin.clinic_id),
            json={"label": "sneaky"},
            headers=auth_headers(user_clinic_a_admin),
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    async def test_clinic_aux_cannot_create_key(
        self,
        app: FastAPI,
        client: AsyncClient,
        user_clinic_a_aux: UserInDB,
        user_clinic_a_admin: UserInDB,
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"label": "aux trying"},
            headers=auth_headers(user_clinic_a_aux),
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    async def test_unauthenticated_request_rejected(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB
    ) -> None:
        response = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"label": "no auth"},
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    async def test_two_keys_can_coexist_for_same_clinic(
        self, app: FastAPI, client: AsyncClient, user_clinic_a_admin: UserInDB
    ) -> None:
        first = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"label": "first"},
            headers=auth_headers(user_clinic_a_admin),
        )
        second = await client.post(
            app.url_path_for("clinic-api-keys:create-key", clinic_id=user_clinic_a_admin.clinic_id),
            json={"label": "second"},
            headers=auth_headers(user_clinic_a_admin),
        )
        assert first.status_code == second.status_code == status.HTTP_201_CREATED
        assert first.json()["public_key"] != second.json()["public_key"]