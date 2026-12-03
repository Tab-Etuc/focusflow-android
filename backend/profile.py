import re
import secrets
import sqlite3
import time

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.auth import EMAIL, _password_hash, _session
from backend.images import validated_image
from backend.session import _matches, get_user

router = APIRouter(tags=["profile"])


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    email: str | None = None
    current_password: str | None = Field(default=None, min_length=1, max_length=1024)
    new_password: str | None = Field(default=None, min_length=8, max_length=1024)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        if value is not None:
            value = value.strip()
            if not value or len(value) > 100:
                raise ValueError("Name must contain 1 to 100 characters")
        return value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        if value is not None:
            value = value.strip().lower()
            if len(value) > 254 or not EMAIL.fullmatch(value):
                raise ValueError("A valid email is required")
        return value


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=254)


class ResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=254)
    code: str = Field(pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=8, max_length=1024)


def _email(value):
    value = value.strip().lower()
    if not EMAIL.fullmatch(value):
        raise HTTPException(422, {"code": "invalid_email"})
    return value


@router.get("/me/profile")
def profile(request: Request, user=Depends(get_user)):
    with request.app.state.db.connect() as conn:
        avatar = conn.execute("SELECT 1 FROM avatars WHERE user_id=?", (user["id"],)).fetchone()
    return {**user, "has_avatar": bool(avatar)}


@router.patch("/me/profile")
def update_profile(body: ProfilePatch, request: Request, user=Depends(get_user)):
    changes = {field for field in body.model_fields_set if getattr(body, field) is not None}
    if not changes or not changes.intersection({"name", "email", "new_password"}):
        raise HTTPException(422, {"code": "no_profile_changes"})
    credential_change = "new_password" in changes or ("email" in changes and body.email != user["email"])
    if credential_change and not body.current_password:
        raise HTTPException(400, {"code": "current_password_required"})
    with request.app.state.db.transaction() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        if not row or not row["active"] or row["email"] != user["email"]:
            raise HTTPException(409, {"code": "profile_changed"})
        if credential_change and not _matches(body.current_password, row["password"]):
            raise HTTPException(403, {"code": "invalid_current_password"})
        if "new_password" in changes and _matches(body.new_password, row["password"]):
            raise HTTPException(400, {"code": "same_password"})
        new_email = body.email if "email" in changes else row["email"]
        new_name = body.name if "name" in changes else row["name"]
        new_password = _password_hash(body.new_password) if "new_password" in changes else row["password"]
        try:
            conn.execute("UPDATE users SET name=?,email=?,password=? WHERE id=?",
                         (new_name, new_email, new_password, user["id"]))
        except sqlite3.IntegrityError:
            raise HTTPException(409, {"code": "email_unavailable"}) from None
        result = {"id": user["id"], "name": new_name, "email": new_email, "role": user["role"]}
        auth = None
        if credential_change:
            conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            conn.execute("DELETE FROM password_resets WHERE user_id=?", (user["id"],))
            conn.execute("DELETE FROM login_failures WHERE email IN (?,?)", (row["email"], new_email))
            token, expires = _session(conn, user["id"], request.app.state.settings.session_hours)
            auth = {"access_token": token, "token_type": "bearer", "expires_at": expires}
    return {"user": result, **(auth or {})}


@router.get("/me/avatar")
def get_avatar(request: Request, user=Depends(get_user)):
    with request.app.state.db.connect() as conn:
        row = conn.execute("SELECT content FROM avatars WHERE user_id=?", (user["id"],)).fetchone()
    if not row:
        raise HTTPException(404, {"code": "avatar_not_found"})
    return Response(row["content"], media_type="image/webp", headers={"Cache-Control": "private, no-store"})


@router.put("/me/avatar")
def put_avatar(request: Request, file: UploadFile = File(...), user=Depends(get_user)):
    content = validated_image(file, 1024 * 1024, side=512)
    with request.app.state.db.transaction() as conn:
        conn.execute("INSERT INTO avatars(user_id,content,updated_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET content=excluded.content,updated_at=excluded.updated_at",
                     (user["id"], content, int(time.time())))
    return {"content_type": "image/webp"}


@router.delete("/me/avatar", status_code=204)
def delete_avatar(request: Request, user=Depends(get_user)):
    with request.app.state.db.transaction() as conn:
        conn.execute("DELETE FROM avatars WHERE user_id=?", (user["id"],))
    return Response(status_code=204)


@router.post("/auth/reset/request")
def request_reset(body: ResetRequest, request: Request):
    email = _email(body.email)
    now = int(time.time())
    mailer = request.app.state.mailer
    if not mailer.configured:
        raise HTTPException(503, {"code": "mail_not_configured"})
    db = request.app.state.db
    delivery = None
    with db.transaction() as conn:
        user = conn.execute("SELECT id,email FROM users WHERE email=? AND active=1", (email,)).fetchone()
        if user:
            reset = conn.execute("SELECT created_at FROM password_resets WHERE user_id=?", (user["id"],)).fetchone()
            if not reset or reset["created_at"] <= now - 60:
                code = f"{secrets.randbelow(1_000_000):06d}"
                digest = mailer.digest(user["id"], code)
                conn.execute("INSERT INTO password_resets(user_id,digest,expires,attempts,created_at) VALUES(?,?,?,0,?) ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,expires=excluded.expires,attempts=0,created_at=excluded.created_at",
                             (user["id"], digest, now + 600, now))
                delivery = (user["id"], user["email"], code, digest)
    if delivery:
        try:
            mailer.send(delivery[1], delivery[2])
        except Exception:
            with db.transaction() as conn:
                conn.execute("DELETE FROM password_resets WHERE user_id=? AND digest=?", (delivery[0], delivery[3]))
            raise HTTPException(503, {"code": "mail_delivery_failed"}) from None
    return {"accepted": True}


@router.post("/auth/reset/confirm")
def confirm_reset(body: ResetConfirm, request: Request):
    email = _email(body.email)
    now = int(time.time())
    mailer = request.app.state.mailer
    if not mailer.configured:
        raise HTTPException(503, {"code": "mail_not_configured"})
    error = None
    with request.app.state.db.transaction() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=? AND active=1", (email,)).fetchone()
        reset = conn.execute("SELECT * FROM password_resets WHERE user_id=?", (user["id"],)).fetchone() if user else None
        if not reset or reset["expires"] <= now or reset["attempts"] >= 5:
            error = "invalid_or_expired_reset"
        elif not secrets.compare_digest(reset["digest"], mailer.digest(user["id"], body.code)):
            conn.execute("UPDATE password_resets SET attempts=attempts+1 WHERE user_id=?", (user["id"],))
            error = "invalid_or_expired_reset"
        elif _matches(body.new_password, user["password"]):
            error = "same_password"
        else:
            conn.execute("UPDATE users SET password=? WHERE id=?", (_password_hash(body.new_password), user["id"]))
            conn.execute("DELETE FROM password_resets WHERE user_id=?", (user["id"],))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            conn.execute("DELETE FROM login_failures WHERE email=?", (email,))
    if error:
        raise HTTPException(400, {"code": error})
    return {"reset": True}
