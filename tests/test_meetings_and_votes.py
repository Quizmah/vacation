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


async def _setup_team_with_member(client):
    owner_id, owner_token = await _register_and_login(client, "owner@example.com", "Owner")
    member_id, member_token = await _register_and_login(client, "anna@example.com", "Anna")
    resp = await client.post(
        "/api/v1/teams",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "Backend"},
    )
    assert resp.status_code == 201, resp.text
    team_id = resp.json()["id"]
    resp = await client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": "anna@example.com"},
    )
    assert resp.status_code == 201, resp.text
    return owner_id, owner_token, member_id, member_token, team_id


@pytest.mark.asyncio
async def test_meeting_full_flow(client):
    owner_id, owner_token, member_id, member_token, team_id = (
        await _setup_team_with_member(client)
    )

    # создать встречу со слотами
    resp = await client.post(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "title": "Sync",
            "description": "Weekly",
            "slots": [
                {"start_at": "2026-01-15T10:00:00Z", "end_at": "2026-01-15T11:00:00Z"},
                {"start_at": "2026-01-15T15:00:00Z", "end_at": "2026-01-15T16:00:00Z"},
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    meeting = resp.json()
    meeting_id = meeting["id"]
    slot1_id = meeting["slots"][0]["id"]
    slot2_id = meeting["slots"][1]["id"]
    assert meeting["status"] == "proposed"
    assert len(meeting["slots"]) == 2
    assert all(not s["is_selected"] for s in meeting["slots"])

    # список встреч команды
    resp = await client.get(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert resp.status_code == 200
    page = resp.json()
    assert page["total"] == 1
    assert page["items"][0]["id"] == meeting_id

    # member голосует
    resp = await client.put(
        f"/api/v1/meetings/{meeting_id}/slots/{slot1_id}/vote",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"response": "yes"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["response"] == "yes"

    # upsert: тот же пользователь меняет голос
    resp = await client.put(
        f"/api/v1/meetings/{meeting_id}/slots/{slot1_id}/vote",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"response": "maybe"},
    )
    assert resp.status_code == 200
    assert resp.json()["response"] == "maybe"

    # owner голосует "no" на второй слот
    resp = await client.put(
        f"/api/v1/meetings/{meeting_id}/slots/{slot2_id}/vote",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"response": "no"},
    )
    assert resp.status_code == 200

    # карточка встречи с голосами
    resp = await client.get(
        f"/api/v1/meetings/{meeting_id}",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    slot1 = next(s for s in body["slots"] if s["id"] == slot1_id)
    assert len(slot1["votes"]) == 1
    assert slot1["votes"][0]["response"] == "maybe"
    assert slot1["votes"][0]["name"] == "Anna"

    # не-author не может подтвердить
    resp = await client.post(
        f"/api/v1/meetings/{meeting_id}/confirm",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"slot_id": slot1_id},
    )
    assert resp.status_code == 403

    # author подтверждает слот
    resp = await client.post(
        f"/api/v1/meetings/{meeting_id}/confirm",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"slot_id": slot1_id},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "confirmed"
    selected = [s for s in body["slots"] if s["is_selected"]]
    assert len(selected) == 1
    assert selected[0]["id"] == slot1_id

    # повторный confirm → 409
    resp = await client.post(
        f"/api/v1/meetings/{meeting_id}/confirm",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"slot_id": slot2_id},
    )
    assert resp.status_code == 409

    # голос после подтверждения → 409
    resp = await client.put(
        f"/api/v1/meetings/{meeting_id}/slots/{slot2_id}/vote",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"response": "yes"},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_meeting_validation_and_permissions(client):
    owner_id, owner_token, member_id, member_token, team_id = (
        await _setup_team_with_member(client)
    )
    outsider_id, outsider_token = await _register_and_login(
        client, "outsider@example.com", "Outsider"
    )

    # слотов меньше двух → 422
    resp = await client.post(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "title": "Bad",
            "slots": [{"start_at": "2026-01-15T10:00:00Z", "end_at": "2026-01-15T11:00:00Z"}],
        },
    )
    assert resp.status_code == 422

    # end_at <= start_at → 400 (Pydantic)
    resp = await client.post(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "title": "Bad",
            "slots": [
                {"start_at": "2026-01-15T11:00:00Z", "end_at": "2026-01-15T10:00:00Z"},
                {"start_at": "2026-01-15T15:00:00Z", "end_at": "2026-01-15T16:00:00Z"},
            ],
        },
    )
    assert resp.status_code == 400

    # посторонний не может создать встречу → 403
    resp = await client.post(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {outsider_token}"},
        json={
            "title": "Hack",
            "slots": [
                {"start_at": "2026-01-15T10:00:00Z", "end_at": "2026-01-15T11:00:00Z"},
                {"start_at": "2026-01-15T15:00:00Z", "end_at": "2026-01-15T16:00:00Z"},
            ],
        },
    )
    assert resp.status_code == 403

    # посторонний не видит карточку встречи → 404
    resp = await client.post(
        f"/api/v1/teams/{team_id}/meetings",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "title": "Sync",
            "slots": [
                {"start_at": "2026-01-15T10:00:00Z", "end_at": "2026-01-15T11:00:00Z"},
                {"start_at": "2026-01-15T15:00:00Z", "end_at": "2026-01-15T16:00:00Z"},
            ],
        },
    )
    meeting_id = resp.json()["id"]
    resp = await client.get(
        f"/api/v1/meetings/{meeting_id}",
        headers={"Authorization": f"Bearer {outsider_token}"},
    )
    assert resp.status_code == 404

    # cancel автором → 200
    resp = await client.post(
        f"/api/v1/meetings/{meeting_id}/cancel",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"

    # после cancel подтвердить нельзя → 409
    slot_id = resp.json()["slots"][0]["id"]
    resp = await client.post(
        f"/api/v1/meetings/{meeting_id}/confirm",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"slot_id": slot_id},
    )
    assert resp.status_code == 409