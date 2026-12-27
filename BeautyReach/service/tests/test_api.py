import os
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import auth
from app.database import engine, get_db
from app.main import app

# Строка bzUghoBzURA из тестовой выборки третьего чекпойнта.
VIDEO = {
    "title": "Beautiful Lower Eye Makeup Tutorial | Soft Glam Eye Makeup for Beginners",
    "duration_s": 38,
    "published_at": "2026-11-28T10:06:47Z",
}


@pytest.fixture
def client():
    # Каждый тест видит временную таблицу на отдельном соединении.
    with engine.connect() as conn:
        conn.execute(text("CREATE TEMP TABLE predictions (LIKE public.predictions INCLUDING ALL)"))
        conn.execute(text("CREATE TEMP SEQUENCE test_ids"))
        conn.execute(text("ALTER TABLE pg_temp.predictions ALTER COLUMN id SET DEFAULT nextval('test_ids')"))

        def test_db():
            with Session(conn, expire_on_commit=False, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        try:
            with TestClient(app) as test_client:
                yield test_client
        finally:
            app.dependency_overrides.clear()
            conn.rollback()


@pytest.fixture
def headers(client):
    data = {"username": "admin", "password": os.environ["ADMIN_PASSWORD"]}
    response = client.post("/login", json=data)
    assert response.status_code == 200
    assert response.json()["expires_in"] == 1800
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_info_and_health(client):
    response = client.get("/info")
    assert response.status_code == 200
    assert response.json()["horizon_days"] == 7
    assert "Ridge" in response.json()["model"]
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert paths["/history"]["delete"]["security"]
    assert "422" in paths["/forward"]["post"]["responses"]


def test_forecast_and_history(client, headers):
    response = client.post("/forward", json=VIDEO)
    assert response.status_code == 200
    result = response.json()
    assert result["predicted_views_d7"] == 215
    assert result["model_version"] == client.get("/info").json()["model_version"]
    page = client.get("/history", headers=headers).json()
    assert page["total"] == 1
    row = page["items"][0]
    assert row["title"] == VIDEO["title"]
    assert row["predicted_views_d7"] == 215
    path = f"/history/{result['id']}"
    assert client.get(path, headers=headers).json() == row
    assert client.delete("/history").status_code == 401
    assert client.get(path, headers=headers).status_code == 200
    assert client.delete("/history", headers=headers).json() == {"deleted": 1}
    assert client.get(path, headers=headers).status_code == 404
    assert client.get("/history", headers=headers).json()["items"] == []


def test_time_zone(client):
    local = dict(VIDEO, published_at="2026-11-28T13:06:47+03:00")
    assert client.post("/forward", json=local).json()["predicted_views_d7"] == 215


@pytest.mark.parametrize("changes", [
    {"title": ""}, {"title": "   "}, {"title": "a" * 101}, {"title": "a\x00b"},
    {"duration_s": 0}, {"duration_s": 3601}, {"duration_s": True}, {"duration_s": 3.5},
    {"published_at": "2026-12-10T00:00:00"}, {"published_at": "bad date"},
    {"views_d7": 123}, {"published_at": 1234}, {"published_at": "-1"},
    {"published_at": "1.25"}, {"published_at": "1700000000.0"},
    {"published_at": "2026-02-29T11:00:00Z"},
])
def test_bad_input(client, headers, changes):
    assert client.post("/forward", json=VIDEO | changes).status_code == 422
    assert client.get("/history", headers=headers).json()["total"] == 0


@pytest.mark.parametrize("duration", [1, 3600])
def test_duration_limits(client, headers, duration):
    video = dict(VIDEO, duration_s=duration, title="a" * 100)
    result = client.post("/forward", json=video)
    assert result.status_code == 200
    row = client.get("/history", headers=headers).json()["items"][0]
    assert row["duration_s"] == duration
    assert row["title"] == video["title"]


def test_forecast_out_of_range(client, headers, monkeypatch):
    monkeypatch.setattr("app.predict.predict_log", lambda video: 50.0)
    assert client.post("/forward", json=VIDEO).status_code == 400
    assert client.get("/history", headers=headers).json()["total"] == 0


def test_search_and_pages(client, headers):
    for title in ("Makeup 100%", "Hair", "MAKEUP tips"):
        assert client.post("/forward", json=dict(VIDEO, title=title)).status_code == 200
    params = {"q": "makeup", "limit": 1, "offset": 1}
    page = client.get("/history", params=params, headers=headers).json()
    assert page["total"] == 2
    assert len(page["items"]) == 1
    assert page["items"][0]["title"] == "Makeup 100%"
    assert client.get("/history", params={"q": "%"}, headers=headers).json()["total"] == 1
    assert client.get("/history?offset=3", headers=headers).json()["items"] == []
    for query in ("limit=0", "limit=101", "offset=-1"):
        assert client.get("/history?" + query, headers=headers).status_code == 422


def test_wrong_login_and_missing_token(client):
    assert client.post("/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.get("/history").status_code == 401
    assert client.get("/history/1").status_code == 401
    assert client.delete("/history").status_code == 401
    assert client.delete("/history", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_token_permissions(client):
    now = datetime.now(UTC)
    for name, seconds, expected in [("admin", -60, 401), ("guest", 60, 403)]:
        token = jwt.encode({"sub": name, "exp": now + timedelta(seconds=seconds)},
                           auth.SECRET, algorithm="HS256")
        response = client.delete("/history", headers={"Authorization": "Bearer " + token})
        assert response.status_code == expected


def test_database_unavailable(client):
    def offline():
        raise OperationalError("test", None, Exception())

    app.dependency_overrides[get_db] = offline
    assert client.get("/health").status_code == 503
    assert client.post("/forward", json=VIDEO).status_code == 503
