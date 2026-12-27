"""Server-side sessions. Passwords and raw session tokens never enter storage."""
import hashlib
import os
import secrets
import time
from collections import deque
from pathlib import Path
from ipaddress import ip_address
from threading import Lock, BoundedSemaphore
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from investment_analyst.persistence import storage

router = APIRouter(prefix="/api/auth")
PATH = Path(".local/forecasts.sqlite3")
TTL = 90 * 86400
TRIAL_INTERVAL = 14 * 86400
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


def guest_keys(request, response=None):
    name = cookie() + "_guest"
    token = request.cookies.get(name)
    if not token:
        if response is None:
            raise HTTPException(403, "Включите cookie и обновите страницу")
        token = secrets.token_urlsafe(32)
    if response is not None:
        response.set_cookie(name, token, max_age=TRIAL_INTERVAL * 2, httponly=True,
                            secure=name.startswith("__Host-"), samesite="lax")
    address = client_address(request)
    browser = "guest:" + token_hash(token)
    return (browser, "ip:" + token_hash(address)) if address else (browser, browser)


def trial_until(keys):
    with database() as db:
        expiry = db.execute("SELECT MAX(expires) FROM guest_trials WHERE fingerprint IN (?,?)", keys).fetchone()[0]
    return expiry if expiry and expiry > int(time.time()) else 0


def consume_trial(keys):
    # The single worker keeps the job running until this transaction commits.
    now = int(time.time())
    with database() as db:
        db.execute("DELETE FROM guest_trials WHERE expires<=?", (now,))
        for key in set(keys):
            db.execute("INSERT INTO guest_trials(fingerprint,expires) VALUES(?,?)", (key, now + TRIAL_INTERVAL))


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


@router.post("/register")
@router.post("/login")
def authenticate(body: Credentials, request: Request, response: Response):
    register = request.url.path.endswith("/register")
    login = body.login.lower()
    address = client_address(request)
    with lock:
        now = time.monotonic()
        while attempts and attempts[0][0] < now - 60:
            attempts.popleft()
        if len(attempts) >= 120 or sum(ip == address or name == login for _, ip, name in attempts) >= 12:
            raise HTTPException(429, "Слишком много попыток. Повторите через минуту.")
        attempts.append((now, address, login))
    with slots, database() as db:
        row = db.execute("SELECT * FROM accounts WHERE login=?", (login,)).fetchone()
        salt = secrets.token_hex(16) if register or not row else row["salt"]
        digest = password_hash(body.password, salt)
        if register:
            if not db.execute("""INSERT INTO accounts(login,salt,digest) VALUES(?,?,?)
                                 ON CONFLICT(login) DO NOTHING""", (login, salt, digest)).rowcount:
                raise HTTPException(409, "Имя уже занято")
        elif not row or not secrets.compare_digest(row["digest"], digest):
            raise HTTPException(401, "Неверное имя или пароль")
        issue(db, login, request, response, TTL)
    return {"login": login, "plan": "free"}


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
