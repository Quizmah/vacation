import pytest


async def _register_and_login(client, email: str, name: str) -> tuple[int, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": name, "password": "secret123"},
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["id"]
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "secret123"},
    )
    assert resp.status_code == 200, resp.text
    return user_id, resp.json()["access_token"]


@pytest.mark.asyncio
async def test_members_and_availability(client):
    owner_id, owner_token = await _register_and_login(client, "owner@example.com", "Owner")
    member_id, member_token = await _register_and_login(client, "anna@example.com", "Anna")

    # owner создаёт команду
    resp = await client.post(
        "/api/v1/teams",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "Backend"},
    )
    assert resp.status_code == 201, resp.text
    team_id = resp.json()["id"]

    # owner добавляет Anna по email
    resp = await client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "anna@example.com"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["role"] == "member"

    # повторное добавление — 409
    resp = await client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "anna@example.com"},
    )
    assert resp.status_code == 409

    # Anna видит команду с двумя участниками
    resp = await client.get(
        f"/api/v1/teams/{team_id}",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["members"]) == 2
    assert {m["name"] for m in body["members"]} == {"Owner", "Anna"}

    # Anna не может добавить участника (не owner) — 403
    resp = await client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"email": "owner@example.com"},
    )
    assert resp.status_code == 403

    # owner не может удалить самого себя — 409
    resp = await client.delete(
        f"/api/v1/teams/{team_id}/members/{owner_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 409

    # owner удаляет Anna — 204
    resp = await client.delete(
        f"/api/v1/teams/{team_id}/members/{member_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 204

    # GET /teams с пагинацией
    resp = await client.get(
        "/api/v1/teams?limit=10&offset=0",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    page = resp.json()
    assert page["total"] == 1
    assert page["items"][0]["role"] == "owner"

    # Anna задаёт доступность: два непересекающихся интервала в понедельник
    resp = await client.put(
        "/api/v1/users/me/availability",
        headers={"Authorization": f"Bearer {member_token}"},
        json={
            "intervals": [
                {"weekday": 0, "start_time": "10:00:00", "end_time": "14:00:00"},
                {"weekday": 0, "start_time": "15:00:00", "end_time": "18:00:00"},
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 2

    # GET возвращает сохранённые интервалы по порядку
    resp = await client.get(
        "/api/v1/users/me/availability",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert resp.status_code == 200
    assert [i["start_time"] for i in resp.json()] == ["10:00:00", "15:00:00"]

    # пересечение интервалов — 409 (сработал EXCLUDE)
    resp = await client.put(
        "/api/v1/users/me/availability",
        headers={"Authorization": f"Bearer {member_token}"},
        json={
            "intervals": [
                {"weekday": 0, "start_time": "10:00:00", "end_time": "14:00:00"},
                {"weekday": 0, "start_time": "13:00:00", "end_time": "16:00:00"},
            ]
        },
    )
    assert resp.status_code == 409

    # после 409 старое расписание не должно остаться «полузаменённым»:
    # транзакция откатилась, но DELETE уже выполнен — проверяем, что состояние консистентно.
    # В нашем сервисе rollback откатывает и DELETE, поэтому расписание осталось прежним.
    resp = await client.get(
        "/api/v1/users/me/availability",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    # end_time <= start_time — 400 (Pydantic)
    resp = await client.put(
        "/api/v1/users/me/availability",
        headers={"Authorization": f"Bearer {member_token}"},
        json={
            "intervals": [
                {"weekday": 1, "start_time": "14:00:00", "end_time": "10:00:00"},
            ]
        },
    )
    assert resp.status_code == 400
