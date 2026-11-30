"""API tests. Run without Docker, Mongo or an API key:

    cd app && pip install -r requirements-dev.txt && pytest -q
"""
import os
import sys

import mongomock
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AI_MODE"] = "mock"

import ai  # noqa: E402
import db  # noqa: E402
from app import app  # noqa: E402

CODE = "def add(a, b):\n    return a + b\n"


@pytest.fixture
def client():
    db.set_db(mongomock.MongoClient().db)
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def create(client, **kw):
    body = {"code": CODE, "language": "python", "level": "beginner", **kw}
    return client.post("/api/snippets", json=body)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json["ai_mode"] == "mock"


def test_create_and_get(client):
    r = create(client, title="Adder")
    assert r.status_code == 201
    s = r.json
    assert s["title"] == "Adder"
    assert s["language"] == "python"
    assert s["explanation"]["summary"]
    assert isinstance(s["explanation"]["issues"], list)

    r2 = client.get(f"/api/snippets/{s['id']}")
    assert r2.status_code == 200
    assert r2.json["code"] == CODE


def test_create_uses_ai_title_when_blank(client):
    r = create(client, title="")
    assert r.json["title"] == "Mock explanation"


@pytest.mark.parametrize("body,field", [
    ({"code": "   "}, "code"),
    ({"code": "x" * 10_001}, "code"),
    ({"code": "x = 1", "level": "wizard"}, "level"),
])
def test_create_validation(client, body, field):
    r = client.post("/api/snippets", json=body)
    assert r.status_code == 400
    assert r.json["field"] == field


def test_list_search_and_filters(client):
    create(client, title="Adder")
    create(client, title="Other", code="console.log(1)", language="javascript")
    assert len(client.get("/api/snippets").json) == 2
    assert [s["title"] for s in client.get("/api/snippets?q=add").json] == ["Adder"]
    assert [s["title"] for s in client.get("/api/snippets?language=javascript").json] == ["Other"]
    assert client.get("/api/snippets/languages").json == ["javascript", "python"]
    # list view omits the heavy explanation field
    assert "explanation" not in client.get("/api/snippets").json[0]


def test_update(client):
    sid = create(client).json["id"]
    r = client.patch(f"/api/snippets/{sid}", json={"title": "New", "favorite": True, "tags": ["Math", "math", " x "], "notes": "hi"})
    assert r.status_code == 200
    assert r.json["title"] == "New"
    assert r.json["favorite"] is True
    assert r.json["tags"] == ["math", "x"]
    assert r.json["notes"] == "hi"
    assert [s["id"] for s in client.get("/api/snippets?favorite=1").json] == [sid]


def test_update_rejects_bad_input(client):
    sid = create(client).json["id"]
    assert client.patch(f"/api/snippets/{sid}", json={"code": "hack"}).status_code == 400
    assert client.patch(f"/api/snippets/{sid}", json={"title": "  "}).status_code == 400
    assert client.patch(f"/api/snippets/{sid}", json={"favorite": "yes"}).status_code == 400


def test_delete(client):
    sid = create(client).json["id"]
    assert client.delete(f"/api/snippets/{sid}").status_code == 204
    assert client.get(f"/api/snippets/{sid}").status_code == 404
    assert client.delete(f"/api/snippets/{sid}").status_code == 404


def test_not_found_and_bad_id(client):
    assert client.get("/api/snippets/not-an-id").status_code == 404
    assert client.get("/api/snippets/507f1f77bcf86cd799439011").status_code == 404


def test_reexplain_changes_level(client):
    sid = create(client).json["id"]
    r = client.post(f"/api/snippets/{sid}/explain", json={"level": "expert"})
    assert r.status_code == 200
    assert r.json["level"] == "expert"
    assert "expert" in r.json["explanation"]["summary"]


def test_ai_error_returns_502_and_logs(client, monkeypatch):
    def boom(*a, **k):
        raise ai.AIError("The Anthropic API key was rejected.")
    monkeypatch.setattr(ai, "explain_code", boom)
    r = create(client)
    assert r.status_code == 502
    assert "rejected" in r.json["error"]
    logs = client.get("/api/logs").json
    assert logs[0]["ok"] is False


def test_prompt_numbers_lines():
    p = ai.build_user_prompt("a\nb", "auto", "expert")
    assert "   1 | a" in p and "   2 | b" in p
    assert "experienced engineer" in p
