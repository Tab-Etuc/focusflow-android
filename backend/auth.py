import hashlib
import re
import secrets
import sqlite3
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, field_validator


router = APIRouter(prefix="/auth", tags=["auth"])
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    email: str
    password: str

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        value = value.strip()
        if not value or len(value) > 100:
            raise ValueError("Name must contain 1 to 100 characters")
        return value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if len(value) > 254 or not EMAIL.fullmatch(value):
            raise ValueError("A valid email is required")
        return value

    @field_validator("password")
    @classmethod
    def valid_password(cls, value):
        if len(value) < 8 or len(value) > 1024:
            raise ValueError("Password must contain 8 to 1024 characters")
        return value


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024, dklen=32)
    return f"scrypt${salt.hex()}${derived.hex()}"


def _session(conn, user_id: int, hours: int) -> tuple[str, int]:
    token = secrets.token_urlsafe(32)
    expires = int(time.time()) + hours * 3600
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    conn.execute("INSERT INTO sessions(token_hash,user_id,expires) VALUES(?,?,?)", (token_hash, user_id, expires))
    return token, expires


@router.post("/register", status_code=201)
def register(body: Registration, request: Request):
    db = request.app.state.db
    password = _password_hash(body.password)
    now = int(time.time())
    try:
        with db.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,'student',?)",
                (body.name, body.email, password, now),
            )
            user_id = cursor.lastrowid
            token, expires = _session(conn, user_id, request.app.state.settings.session_hours)
            conn.execute("INSERT INTO audit(actor_id,action,created_at) VALUES(?,?,?)", (user_id, "register", now))
    except sqlite3.IntegrityError:
        # Never return SQL details for uniqueness or other integrity failures.
        raise HTTPException(status_code=409, detail={"code": "email_unavailable"}) from None
    return {"access_token": token, "token_type": "bearer", "expires_at": expires,
            "user": {"id": user_id, "name": body.name, "email": body.email, "role": "student"}}
