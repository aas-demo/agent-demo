import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _clean_state():
    main.reset()
    yield
    main.reset()


def test_todo_api_supports_frontend_operations_and_filters():
    first = client.post("/todos", json={"title": "Read a book"}).json()
    second = client.post("/todos", json={"title": "Buy MILK"}).json()
    assert client.patch(f"/todos/{first['id']}", json={"done": True}).json()["done"] is True

    assert [todo["id"] for todo in client.get("/todos?done=false").json()] == [second["id"]]
    assert [todo["id"] for todo in client.get("/todos?search=milk").json()] == [second["id"]]
    assert [todo["title"] for todo in client.get("/todos?sort_by=title").json()] == ["Buy MILK", "Read a book"]
    assert client.get(f"/todos/{first['id']}").json()["title"] == "Read a book"

    updated = client.patch(f"/todos/{second['id']}", json={"title": "Buy oat milk"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Buy oat milk"
    assert client.delete(f"/todos/{first['id']}").status_code == 204
    assert [todo["id"] for todo in client.get("/todos").json()] == [second["id"]]
