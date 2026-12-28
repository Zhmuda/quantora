"""Server-side sessions. Passwords and raw session tokens never enter storage."""
import hashlib
import os
import secrets
import time
from collections import deque
from pathlib import Path
from ipaddress import ip_address
from datetime import datetime, timedelta, timezone
from threading import Lock, BoundedSemaphore
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from investment_analyst.persistence import storage

router = APIRouter(prefix="/api/auth")
PATH = Path(".local/forecasts.sqlite3")
TTL = 90 * 86400
FREE_LIMIT = 3
attempts = deque()
lock = Lock()
slots = BoundedSemaphore(2)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    login: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,40}$")
    password: str = Field(min_length=12, max_length=128)


class Subscription(BaseModel):
    login: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,40}$")
    plan: Literal["free", "pro"]


def database():
    return storage.database(PATH, "forecasts")


def cookie():
    return "__Host-quantora" if os.getenv("QUANTORA_HTTPS") == "1" else "quantora_session"


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def client_address(request):
    # Production Nginx overwrites X-Real-IP with $remote_addr. Dev ignores forwarded headers.
    address = request.client.host if request.client else ""
    if os.getenv("QUANTORA_HTTPS") == "1":
        address = request.headers.get("x-real-ip", "")
    try:
        return str(ip_address(address))
    except ValueError:
        return ""


def quota_day():
    return datetime.now(timezone(timedelta(hours=3))).date()


def quota(login, day=None):
    day = day or quota_day()
    with database() as db:
        row = db.execute("SELECT used FROM daily_analysis WHERE login=? AND day=?",
                         (login, day.isoformat())).fetchone()
    return {"remaining": FREE_LIMIT - (row[0] if row else 0), "limit": FREE_LIMIT,
            "reset": (day + timedelta(days=1)).isoformat() + "T00:00:00+03:00"}


def consume(login, day):
    with database() as db:
        changed = db.execute("""INSERT INTO daily_analysis(login,day,used) VALUES(?,?,1)
            ON CONFLICT(login) DO UPDATE SET day=excluded.day,
            used=CASE WHEN daily_analysis.day=excluded.day THEN daily_analysis.used+1 ELSE 1 END
            WHERE daily_analysis.day<excluded.day
               OR (daily_analysis.day=excluded.day AND daily_analysis.used<?)""",
            (login, day, FREE_LIMIT))
        # Yesterday's slower job must not reset today's counter.
        if not changed.rowcount and db.execute("SELECT day FROM daily_analysis WHERE login=?", (login,)).fetchone()[0] <= day:
            raise ValueError("Дневной лимит исчерпан")


def current(request):
    token = request.cookies.get(cookie())
    if token:
        with database() as db:
            row = db.execute("""SELECT a.login,a.plan FROM sessions s JOIN accounts a ON a.login=s.login
                               WHERE s.token=? AND s.expires>?""", (token_hash(token), int(time.time()))).fetchone()
            if row:
                if row["login"] == "@admin":
                    return {"login": "@admin", "plan":"admin"}
                return {"login": row["login"], "plan": "free"}  # Pro is not available yet.
    return {"login": None, "plan": "guest"}


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3,
                          maxmem=64*1024*1024).hex()


def limit_attempts(request, login):
    address = client_address(request)
    with lock:
        now = time.monotonic()
        while attempts and attempts[0][0] < now - 60:
            attempts.popleft()
        if len(attempts) >= 120 or sum(ip == address or name == login for _, ip, name in attempts) >= 12:
            raise HTTPException(429, "Слишком много попыток. Повторите через минуту.")
        attempts.append((now, address, login))


def new_code(db, login, response):
    code = secrets.token_hex(16)
    db.execute("""INSERT INTO recovery_codes(login,digest) VALUES(?,?)
                  ON CONFLICT(login) DO UPDATE SET digest=excluded.digest""",
               (login, token_hash(code)))
    response.headers["Cache-Control"] = "no-store"
    return {"recovery_code": code}


def locked_account(db, login):
    # Serialize login and recovery so an old password cannot create a session after reset.
    suffix = " FOR UPDATE" if storage.POSTGRES else ""
    return db.execute("SELECT * FROM accounts WHERE login=?" + suffix, (login,)).fetchone()


class Reset(Credentials):
    code: str = Field(pattern=r"^[0-9a-fA-F]{32}$")


@router.post("/recover")
def recover(body: Reset, request: Request, response: Response):
    login = body.login.lower()
    limit_attempts(request, login)
    with slots, database() as db:
        locked_account(db, login)
        removed = db.execute("DELETE FROM recovery_codes WHERE login=? AND digest=?",
                             (login, token_hash(body.code.lower())))
        if not removed.rowcount:
            raise HTTPException(400, "Неверное имя или резервный код")
        salt = secrets.token_hex(16)
        db.execute("UPDATE accounts SET salt=?,digest=? WHERE login=?",
                   (salt, password_hash(body.password, salt), login))
        db.execute("DELETE FROM sessions WHERE login=?", (login,))
        return new_code(db, login, response)


@router.post("/recovery-code")
def rotate_code(body: Credentials, request: Request, response: Response):
    login = body.login.lower()
    limit_attempts(request, login)
    if current(request)["login"] != login:
        raise HTTPException(401, "Войдите в аккаунт")
    with slots, database() as db:
        row = locked_account(db, login)
        if not row or not secrets.compare_digest(password_hash(body.password, row["salt"]), row["digest"]):
            raise HTTPException(401, "Неверное имя или пароль")
        return new_code(db, login, response)


@router.post("/register")
@router.post("/login")
def authenticate(body: Credentials, request: Request, response: Response):
    register = request.url.path.endswith("/register")
    login = body.login.lower()
    limit_attempts(request, login)
    result = {"login": login, "plan": "free"}
    with slots, database() as db:
        row = locked_account(db, login)
        salt = secrets.token_hex(16) if register or not row else row["salt"]
        digest = password_hash(body.password, salt)
        if register:
            if not db.execute("""INSERT INTO accounts(login,salt,digest) VALUES(?,?,?)
                                 ON CONFLICT(login) DO NOTHING""", (login, salt, digest)).rowcount:
                raise HTTPException(409, "Имя уже занято")
        elif not row or not secrets.compare_digest(row["digest"], digest):
            raise HTTPException(401, "Неверное имя или пароль")
        if register:
            result.update(new_code(db, login, response))
        issue(db, login, request, response, TTL)
    if register:
        from .metrics import record
        record("register", login, request.query_params.get("source"))
    return result


def operator(request, response):
    # Reserved name is outside the public login grammar.
    with database() as db:
        db.execute("INSERT INTO accounts(login,salt,digest) VALUES('@admin','','') ON CONFLICT(login) DO NOTHING")
        issue(db, "@admin", request, response, 1800)
    return {"ok": True}


def issue(db, login, request, response, ttl):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires<=? OR token=?",
               (now, token_hash(request.cookies.get(cookie(), ""))))
    db.execute("INSERT INTO sessions(token,login,expires) VALUES(?,?,?)",
               (token_hash(token), login, now + ttl))
    response.set_cookie(cookie(), token, max_age=ttl, httponly=True, secure=cookie().startswith("__Host-"),
                    samesite="lax", path="/")


@router.post("/logout")
def logout(request: Request, response: Response):
    with database() as db:
        db.execute("DELETE FROM sessions WHERE token=?", (token_hash(request.cookies.get(cookie(), "")),))
    response.delete_cookie(cookie(), secure=cookie().startswith("__Host-"), httponly=True)
    return {"ok": True}


def subscribe(body):
    with database() as db:
        if not db.execute("UPDATE accounts SET plan=? WHERE login=?", (body.plan, body.login.lower())).rowcount:
            raise HTTPException(404, "Пользователь не найден")
    return body
