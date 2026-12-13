import csv
from collections import Counter
from io import BytesIO, StringIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from main import app
from quest import HEROES, QUESTIONS, winner

HEADERS = {"X-Quest": "1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "пароль-теста")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECURE_COOKIES", "0")
    with TestClient(app, headers=HEADERS) as session:
        yield session


def test_content():
    assert len(QUESTIONS) == 10
    assert all(len(q["options"]) == 4 for q in QUESTIONS)
    assert Counter(o["hero"] for q in QUESTIONS for o in q["options"]) == {
        "spider": 6,
        "iron": 7,
        "flash": 6,
        "cat": 7,
        "captain": 7,
        "hulk": 7,
    }


@pytest.mark.parametrize("hero", HEROES)
def test_all_heroes(hero):
    key = "cat" if hero == "supercat" else hero
    answers = [
        next((j for j, o in enumerate(q["options"]) if o["hero"] == key), 0)
        for q in QUESTIONS
    ]
    if hero == "supercat":
        answers[9] = 1
    assert winner(answers) == hero


def test_last_among_leaders():
    # Four leaders on two votes each. Last answer is for a non-leader.
    assert winner([0, 0, 0, 0, 0, 0, 1, 0, 0, 0]) == "iron"
    # Intuition wins a three-way tie with the very last answer.
    assert winner([2, 0, 0, 0, 0, 0, 1, 1, 0, 0]) == "cat"


@pytest.mark.parametrize("name", ["   ", "1", "<test>", "=SUM(1)", "Я" * 31])
def test_invalid_start(client, name):
    assert client.post("/api/start", json={"name": name}).status_code == 422
    assert client.get("/api/game").json() is None


def test_state(client):
    data = client.post("/api/start", json={"name": "  Аня-Мария "}).json()
    assert data["name"] == "Аня-Мария" and data["step"] == 0
    assert data == client.get("/api/game").json()
    assert "hero" not in str(data)
    assert client.get("/api/diploma/1/png").status_code == 404
    first = {"id": data["id"], "step": 0, "option": 1}
    assert client.post("/api/answer", json={**first, "option": -1}).status_code == 422
    assert client.post("/api/answer", json={**first, "step": 2}).json() == data
    for _ in range(2):
        assert client.post("/api/answer", json=first).json()["step"] == 1
    assert client.get("/api/game").json()["step"] == 1
    client.post("/api/reset")
    assert not client.get("/api/game").json()
    client.post("/api/start", json={"name": "Аня"})
    assert client.post("/api/answer", json=first).status_code == 409


def login(client):
    assert client.post("/api/admin/login", json={"password": "пароль-теста"}).is_success


def test_diploma_and_journal(client):
    run = client.post("/api/start", json={"name": "Миша"}).json()
    for step in range(10):
        run = client.post(
            "/api/answer", json={"id": run["id"], "step": step, "option": 0}
        ).json()
    assert run["result"][0] == "Флэш"
    assert client.get("/api/game").json() == run
    base = f"/api/diploma/{run['id']}/"
    assert client.get(base + "preview").headers["content-type"] == "image/jpeg"
    assert client.get(base + "pdf").content.startswith(b"%PDF")
    png = client.get(base + "png")
    assert png.headers["cache-control"] == "private, no-store"
    assert Image.open(BytesIO(png.content)).size == (2480, 3508)
    client.post("/api/reset")
    client.post("/api/start", json={"name": "Миша"})
    assert client.get(base + "pdf").status_code == 404
    login(client)
    journal = client.get("/api/admin/stats").json()["runs"]
    assert len(journal) == 2
    second, first = journal
    assert second["answers"] == [] and second["hero"] is None
    assert "token" not in first
    assert first["png"] == first["pdf"] == 1 and first["hero"] == "flash"
    for exclude in [True, False]:
        assert client.post("/api/admin/runs/1", json={"excluded": exclude}).is_success
        assert client.get("/api/admin/stats").json()["runs"][1]["excluded"] == exclude
        data = client.get("/api/admin/export").content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(data), delimiter=";"))
        assert len(rows) == (2 if exclude else 3)
        assert all(len(r) == 19 for r in rows)
        assert ("Флэш" in data) != exclude


def test_auth(client):
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/export").status_code == 401
    assert client.post("/api/admin/runs/1", json={"excluded": True}).status_code == 401
    assert client.post("/api/admin/login", json={"password": "no"}).status_code == 401
    assert (
        client.post(
            "/api/start", json={"name": "Миша"}, headers={"X-Quest": ""}
        ).status_code
        == 403
    )
    login(client)
    assert client.get("/api/admin/stats").is_success
    client.post("/api/admin/logout")
    assert client.get("/api/admin/stats").status_code == 401
