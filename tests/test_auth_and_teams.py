import pytest


@pytest.mark.asyncio
async def test_register_login_create_team(client):
    # регистрация
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "ivan@example.com", "name": "Ivan", "password": "secret123"},
    )
    assert resp.status_code == 201
    user = resp.json()
    assert user["email"] == "ivan@example.com"

    # повторная регистрация с тем же email в другом регистре — 409
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "IVAN@example.com", "name": "Ivan2", "password": "secret123"},
    )
    assert resp.status_code == 409

    # вход
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "ivan@example.com", "password": "secret123"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]

    # /users/me
    resp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["id"] == user["id"]

    # создание команды
    resp = await client.post(
        "/api/v1/teams",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Backend"},
    )
    assert resp.status_code == 201
    team = resp.json()
    assert team["owner_id"] == user["id"]
