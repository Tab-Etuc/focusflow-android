import hashlib
import hmac
import secrets
import time
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import _password_hash, _session

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)
Role = Literal["student", "teacher", "admin"]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)
    role: Role


def public_user(row):
    return {key: row[key] for key in ("id", "name", "email", "role")}


def _digest(credential):
    return hashlib.sha256(credential.encode()).hexdigest()


@lru_cache(maxsize=1)
def _dummy_hash():
    return _password_hash(secrets.token_hex(24))


def _matches(candidate, stored):
    scheme, salt, _ = stored.split("$")
    return scheme == "scrypt" and hmac.compare_digest(_password_hash(candidate, bytes.fromhex(salt)), stored)


def _login(body, request):
    email = body.email.strip().lower()
    db = request.app.state.db
    now = int(time.time())
    with db.connect() as conn:
        original = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        lock = conn.execute("SELECT * FROM login_failures WHERE email=?", (email,)).fetchone()
    if lock and lock["locked_until"] > now:
        raise HTTPException(429, {"code": "login_locked", "remaining": 0})

    valid = _matches(body.password, original["password"] if original else _dummy_hash())
    error = result = None
    now = int(time.time())
    with db.transaction() as conn:
        current = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        lock = conn.execute("SELECT * FROM login_failures WHERE email=?", (email,)).fetchone()
        if lock and lock["locked_until"] > now:
            error = HTTPException(429, {"code": "login_locked", "remaining": 0})
        elif not (valid and current and original and current["password"] == original["password"]):
            count = lock["count"] + 1 if lock and now-lock["first_at"] < 900 and not lock["locked_until"] else 1
            start = lock["first_at"] if count > 1 else now
            until = now + 900 if count >= 5 else 0
            conn.execute(
                "INSERT INTO login_failures(email,count,first_at,locked_until) VALUES(?,?,?,?) "
                "ON CONFLICT(email) DO UPDATE SET count=excluded.count,first_at=excluded.first_at,locked_until=excluded.locked_until",
                (email, count, start, until),
            )
            error = HTTPException(429 if until else 401, {"code": "login_locked" if until else "invalid_credentials", "remaining": max(0, 5-count)})
        else:
            conn.execute("DELETE FROM login_failures WHERE email=?", (email,))
            if (not current["active"] or current["role"] != body.role
                    or conn.execute("SELECT 1 FROM demo_student WHERE user_id=?", (current["id"],)).fetchone()):
                error = HTTPException(403, {"code": "account_disabled_or_role_mismatch"})
            else:
                credential, expires = _session(conn, current["id"], request.app.state.settings.session_hours)
                conn.execute("INSERT INTO audit(actor_id,action,created_at) VALUES(?,'login',?)", (current["id"], now))
                result = {"access_token": credential, "token_type": "bearer", "expires_at": expires, "user": public_user(current)}
    if error:
        raise error
    return result


@router.post("/login")
def login(body: Login, request: Request):
    if body.role == "admin":
        raise HTTPException(403, {"code": "use_admin_entry"})
    return _login(body, request)


@router.post("/admin/login")
def admin_login(body: Login, request: Request):
    if body.role != "admin":
        raise HTTPException(403, {"code": "admin_only"})
    return _login(body, request)


@router.post("/demo-login")
def demo_login(request: Request):
    now = int(time.time())
    with request.app.state.db.transaction() as conn:
        student = conn.execute(
            """SELECT u.id,u.name,u.email,u.role FROM demo_student d
               JOIN users u ON u.id=d.user_id WHERE u.active=1 AND u.role='student'"""
        ).fetchone()
        if not student:
            raise HTTPException(404, {"code": "demo_unavailable"})
        conn.execute("DELETE FROM sessions WHERE user_id=? AND expires<=?", (student["id"], now))
        token, expires = _session(conn, student["id"], min(2, request.app.state.settings.session_hours))
    return {"access_token": token, "token_type": "bearer", "expires_at": expires, "user": public_user(student)}


def get_user(request: Request, authorization: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not authorization or len(authorization.credentials) > 256:
        raise HTTPException(401, {"code": "authentication_required"})
    with request.app.state.db.connect() as conn:
        row = conn.execute(
            """SELECT u.id,u.name,u.email,u.role,d.user_id AS demo_user_id
               FROM users u JOIN sessions s ON s.user_id=u.id
               LEFT JOIN demo_student d ON d.user_id=u.id
               WHERE s.token_hash=? AND s.expires>? AND u.active=1
               AND (d.user_id IS NULL OR u.role='student')""",
            (_digest(authorization.credentials), int(time.time())),
        ).fetchone()
    if not row:
        raise HTTPException(401, {"code": "session_invalid"})
    if (row["demo_user_id"] and request.method not in {"GET", "HEAD"}
            and request.url.path.rstrip("/") not in {"/auth/logout", "/web-media"}):
        raise HTTPException(403, {"code": "demo_read_only"})
    return public_user(row)


def require_role(*roles):
    def check(user=Depends(get_user)):
        if user["role"] not in roles:
            raise HTTPException(403, {"code": "forbidden"})
        return user
    return check


@router.get("/me")
def me(user=Depends(get_user)):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, authorization: HTTPAuthorizationCredentials = Depends(bearer), user=Depends(get_user)):
    with request.app.state.db.transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (_digest(authorization.credentials),))
        conn.execute("INSERT INTO audit(actor_id,action,created_at) VALUES(?,'logout',?)", (user["id"], int(time.time())))
    return Response(status_code=204)
