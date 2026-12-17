import json

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.places.providers import FakePlacesProvider

FILTERS = {"cuisines": ["chinese", "japanese"], "price_levels": [], "location": {"kind": "city", "city": "Toronto"}}


@pytest.fixture
def client():
    settings = Settings(places_provider="fake", max_room_size=10, room_create_limit_per_day=10)
    app = create_app(
        settings,
        redis_factory=lambda: fakeredis.FakeAsyncRedis(decode_responses=True),
        provider=FakePlacesProvider(),
    )
    with TestClient(app) as c:
        yield c


def create(client: TestClient, name: str = "Host") -> dict:
    resp = client.post("/api/rooms", json={"host_name": name, "filters": FILTERS})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_room_returns_ten_restaurants_and_host(client):
    room = create(client)
    state = room["room"]
    assert len(state["code"]) == 6
    assert len(state["restaurants"]) == 10
    assert {r["cuisine"] for r in state["restaurants"]} == {"chinese", "japanese"}
    assert [p["name"] for p in state["participants"]] == ["Host"]
    assert state["status"] == "voting"


def test_results_appear_when_everyone_votes(client):
    room = create(client)
    code = room["room"]["code"]
    ids = [r["id"] for r in room["room"]["restaurants"]]
    guest = client.post(f"/api/rooms/{code.lower()}/join", json={"name": "Guest"}).json()

    state = client.post(f"/api/rooms/{code}/ballot", json={"token": room["token"], "picks": ids[:3]}).json()
    assert state["status"] == "voting"
    assert state["results"] is None
    assert [p["has_voted"] for p in state["participants"]] == [True, False]

    state = client.post(f"/api/rooms/{code}/ballot", json={"token": guest["token"], "picks": [ids[1], ids[0]]}).json()
    assert state["status"] == "closed"
    # ids[0] and ids[1] tie on points and first-place votes; restaurants are
    # listed best-rated first, so ids[0] wins the tie-break.
    assert [r["restaurant"]["id"] for r in state["results"]] == [ids[0], ids[1], ids[2]]

    late = client.post(f"/api/rooms/{code}/join", json={"name": "Late"})
    assert late.status_code == 409


def test_room_size_cap(client):
    code = create(client)["room"]["code"]
    for i in range(9):
        assert client.post(f"/api/rooms/{code}/join", json={"name": f"p{i}"}).status_code == 200
    resp = client.post(f"/api/rooms/{code}/join", json={"name": "eleventh"})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "full"


def test_solo_voter_never_gets_results(client):
    room = create(client)
    code = room["room"]["code"]
    ids = [r["id"] for r in room["room"]["restaurants"]]
    state = client.post(f"/api/rooms/{code}/ballot", json={"token": room["token"], "picks": ids[:1]}).json()
    # The host is the only participant and has voted, but one vote isn't a group decision.
    assert state["status"] == "voting"
    resp = client.post(f"/api/rooms/{code}/close", json={"host_token": room["host_token"]})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "not_enough_votes"


def test_host_can_close_early_but_guests_cannot(client):
    room = create(client)
    code = room["room"]["code"]
    ids = [r["id"] for r in room["room"]["restaurants"]]
    guest = client.post(f"/api/rooms/{code}/join", json={"name": "Guest"}).json()
    client.post(f"/api/rooms/{code}/join", json={"name": "Never votes"})
    client.post(f"/api/rooms/{code}/ballot", json={"token": guest["token"], "picks": [ids[4]]})

    # Only one ballot so far.
    assert client.post(f"/api/rooms/{code}/close", json={"host_token": room["host_token"]}).status_code == 409

    client.post(f"/api/rooms/{code}/ballot", json={"token": room["token"], "picks": [ids[4], ids[2]]})
    assert client.post(f"/api/rooms/{code}/close", json={"host_token": guest["token"]}).status_code == 403
    state = client.post(f"/api/rooms/{code}/close", json={"host_token": room["host_token"]}).json()
    assert state["status"] == "closed"
    assert [r["restaurant"]["id"] for r in state["results"]] == [ids[4], ids[2]]


def test_ballot_validation(client):
    room = create(client)
    code = room["room"]["code"]
    ids = [r["id"] for r in room["room"]["restaurants"]]
    post = lambda body: client.post(f"/api/rooms/{code}/ballot", json=body)

    assert post({"token": "nope", "picks": ids[:1]}).status_code == 403
    assert post({"token": room["token"], "picks": ["not-in-room"]}).status_code == 422
    assert post({"token": room["token"], "picks": [ids[0], ids[0]]}).status_code == 422
    assert post({"token": room["token"], "picks": ids[:6]}).status_code == 422


def test_room_creation_cap_is_global(client):
    for i in range(10):
        resp = client.post(
            "/api/rooms",
            json={"host_name": "Host", "filters": FILTERS},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
        assert resp.status_code == 201
    resp = client.post("/api/rooms", json={"host_name": "Host", "filters": FILTERS},
                       headers={"X-Forwarded-For": "10.0.0.99"})
    assert resp.status_code == 429
    assert resp.json()["detail"]["code"] == "rate_limited"


def test_unknown_room_is_404(client):
    assert client.get("/api/rooms/ZZZZZZ").status_code == 404


def test_websocket_pushes_updates(client):
    room = create(client)
    code = room["room"]["code"]
    with client.websocket_connect(f"/api/rooms/{code}/ws") as ws:
        assert len(json.loads(ws.receive_text())["participants"]) == 1
        client.post(f"/api/rooms/{code}/join", json={"name": "Guest"})
        assert [p["name"] for p in json.loads(ws.receive_text())["participants"]] == ["Host", "Guest"]
