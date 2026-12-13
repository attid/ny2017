import csv
import io
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from diploma import render
from quest import HEROES, QUESTIONS, ROOT, winner


def connect():
    db = sqlite3.connect(Path(os.getenv("DATA_DIR", "data")) / "quest.db", timeout=10)
    db.row_factory = sqlite3.Row
    return db


@asynccontextmanager
async def lifespan(app):
    if not os.getenv("ADMIN_PASSWORD", "").strip():
        raise RuntimeError("Set ADMIN_PASSWORD before starting")
    Path(os.getenv("DATA_DIR", "data")).mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
            started INTEGER NOT NULL, updated INTEGER NOT NULL, answers TEXT DEFAULT '[]',
            hero TEXT, png INTEGER DEFAULT 0, pdf INTEGER DEFAULT 0
        )""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS excluded (run_id INTEGER PRIMARY KEY REFERENCES runs(id))"
        )
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"))


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method == "POST" and request.headers.get("x-quest") != "1":
        return Response(status_code=403)
    response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    )
    return response


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/admin")
def admin():
    return FileResponse(ROOT / "admin.html")


def cookie(response, key, token, age):
    response.set_cookie(
        key,
        token,
        max_age=age,
        httponly=True,
        samesite="lax",
        secure=os.getenv("SECURE_COOKIES") == "1",
    )


def current(db, request):
    return db.execute(
        "SELECT * FROM runs WHERE token=?", (request.cookies.get("quest"),)
    ).fetchone()


def state(run):
    if not run:
        return None
    step = len(json.loads(run["answers"]))
    result = {
        "id": run["id"],
        "name": run["name"],
        "step": step,
        "total": len(QUESTIONS),
    }
    if run["hero"]:
        result["result"] = HEROES[run["hero"]]
    else:
        q = QUESTIONS[step]
        result.update(question=q["text"], options=[o["text"] for o in q["options"]])
    return result


@app.get("/api/game")
def game(request: Request):
    with closing(connect()) as db:
        return state(current(db, request))


class Start(BaseModel):
    name: str = Field(max_length=50)


@app.post("/api/start")
def start(body: Start, response: Response):
    name = " ".join(body.name.split())
    if len(name) > 30 or not re.fullmatch(
        r"[А-Яа-яЁёA-Za-zÀ-ÖØ-öø-ÿІіЇїЄєҐґЎў]+(?:[ ’'-][А-Яа-яЁёA-Za-zÀ-ÖØ-öø-ÿІіЇїЄєҐґЎў]+)*",
        name,
    ):
        raise HTTPException(422, "Напиши имя буквами, до 30 знаков.")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with closing(connect()) as db, db:
        cursor = db.execute(
            "INSERT INTO runs (name, token, started, updated) VALUES(?,?,?,?)",
            (name, token, now, now),
        )
        cookie(response, "quest", token, 7 * 86400)
        return state(
            {"id": cursor.lastrowid, "name": name, "answers": "[]", "hero": None}
        )


class Choice(BaseModel):
    id: int
    step: int
    option: int = Field(strict=True, ge=0, lt=4)


@app.post("/api/answer")
def answer(body: Choice, request: Request):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        run = current(db, request)
        if not run or body.id != run["id"]:
            raise HTTPException(409, "Прохождение изменилось. Обнови страницу.")
        answers = json.loads(run["answers"])
        # A retried click or another tab should never advance the next question.
        if run["hero"] or body.step != len(answers):
            return state(run)
        answers.append(body.option)
        hero = winner(answers) if len(answers) == len(QUESTIONS) else None
        db.execute(
            "UPDATE runs SET answers=?,updated=?,hero=? WHERE id=?",
            (json.dumps(answers), int(time.time()), hero, run["id"]),
        )
        return state(current(db, request))


@app.post("/api/reset")
def reset(response: Response):
    response.delete_cookie("quest")


@app.get("/api/diploma/{run_id}/{fmt}")
def diploma(request: Request, run_id: int, fmt: Literal["preview", "pdf", "png"]):
    with closing(connect()) as db:
        run = current(db, request)
    if not run or run["id"] != run_id or not run["hero"]:
        raise HTTPException(404)
    content = render(run["hero"], run["name"], fmt)
    if fmt == "preview":
        return Response(content, media_type="image/jpeg")
    with closing(connect()) as db, db:
        db.execute(f"UPDATE runs SET {fmt}=1 WHERE id=?", (run_id,))
    return Response(
        content,
        media_type={"pdf": "application/pdf", "png": "image/png"}[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="diplom-{run_id}.{fmt}"'
        },
    )


# One server process. A restart also revokes admin sessions.
sessions = {}
attempts = []
auth_lock = Lock()


class Login(BaseModel):
    password: str


@app.post("/api/admin/login")
def login(body: Login, response: Response):
    with auth_lock:
        now = time.monotonic()
        attempts[:] = [t for t in attempts if t > now - 60]
        if len(attempts) >= 15:
            raise HTTPException(429, "Слишком много попыток. Подождите минуту.")
        if not secrets.compare_digest(
            body.password.encode(), os.environ["ADMIN_PASSWORD"].encode()
        ):
            attempts.append(now)
            raise HTTPException(401, "Неверный пароль")
        token = secrets.token_urlsafe(32)
        for key in list(sessions):
            if sessions[key] < now:
                del sessions[key]
        sessions[token] = now + 28800
        cookie(response, "admin", token, 28800)


@app.post("/api/admin/logout")
def logout(request: Request, response: Response):
    with auth_lock:
        sessions.pop(request.cookies.get("admin"), None)
    response.delete_cookie("admin")


def require_admin(request: Request):
    if sessions.get(request.cookies.get("admin"), 0) <= time.monotonic():
        raise HTTPException(401)


class Visibility(BaseModel):
    excluded: bool


@app.post("/api/admin/runs/{run_id}", dependencies=[Depends(require_admin)])
def visibility(run_id: int, body: Visibility):
    with closing(connect()) as db, db:
        if not db.execute("SELECT 1 FROM runs WHERE id=?", (run_id,)).fetchone():
            raise HTTPException(404)
        if body.excluded:
            db.execute("INSERT OR IGNORE INTO excluded VALUES(?)", (run_id,))
        else:
            db.execute("DELETE FROM excluded WHERE run_id=?", (run_id,))


def journal(request: Request):
    require_admin(request)
    with closing(connect()) as db:
        rows = db.execute(
            """SELECT id,name,started,updated,answers,hero,png,pdf,run_id IS NOT NULL AS excluded
               FROM runs LEFT JOIN excluded ON run_id=id ORDER BY id DESC"""
        )
        return [dict(dict(row), answers=json.loads(row["answers"])) for row in rows]


@app.get("/api/admin/stats")
def stats(runs: Annotated[list, Depends(journal)]):
    return {"runs": runs, "heroes": HEROES, "questions": QUESTIONS}


@app.get("/api/admin/export")
def export(runs: Annotated[list, Depends(journal)]):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "№",
            "Имя",
            "Старт UTC",
            "Последний ответ UTC",
            "Ответов",
            "Герой",
            "Суперсила",
            "PNG",
            "PDF",
        ]
        + [q["text"] for q in QUESTIONS]
    )
    for run in runs:
        if run["excluded"]:
            continue
        hero = HEROES.get(run["hero"], ["", ""])
        times = [
            time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(run[k]))
            for k in ("started", "updated")
        ]
        answers = [q["options"][a]["text"] for q, a in zip(QUESTIONS, run["answers"])]
        writer.writerow(
            [
                run["id"],
                run["name"],
                *times,
                len(answers),
                *hero[:2],
                run["png"],
                run["pdf"],
                *answers,
            ]
            + [""] * (len(QUESTIONS) - len(answers))
        )
    return Response(
        output.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=quest.csv"},
    )
