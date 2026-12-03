import csv
import hashlib
import io
import secrets
import time

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from backend.auth import EMAIL, _password_hash, _session
from backend.courses import MANAGERS, record, require_course
from backend.session import _dummy_hash, public_user, require_role

router = APIRouter(tags=["enrollment"])


class Assignment(BaseModel):
    email: str = Field(min_length=1, max_length=254)


class Activation(BaseModel):
    code: str = Field(min_length=16, max_length=128)
    password: str = Field(min_length=8, max_length=1024)


def _enroll(conn, course_id, student_id, now):
    conn.execute(
        "INSERT INTO enrollments(course_id,user_id,active,joined_at,changed_at) VALUES(?,?,1,?,?) "
        "ON CONFLICT(course_id,user_id) DO UPDATE SET active=1,changed_at=excluded.changed_at WHERE active=0",
        (course_id, student_id, now, now),
    )


def _digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def _invite(conn, user_id, now):
    code = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO account_invites(user_id,digest,expires) VALUES(?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,expires=excluded.expires",
        (user_id, _digest(code), now + 86400),
    )
    return code


@router.get("/courses/{course_id}/enrollments")
def list_enrollments(course_id: int, request: Request, user=Depends(require_role(*MANAGERS)),
                     after: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    with request.app.state.db.connect() as conn:
        require_course(conn, user, course_id, manage=True)
        rows = conn.execute(
            "SELECT u.id,u.name,u.email,u.active AS account_active,e.active,e.joined_at,e.changed_at "
            "FROM enrollments e JOIN users u ON e.user_id=u.id WHERE e.course_id=? AND u.id>? ORDER BY u.id LIMIT ?",
            (course_id, after, limit+1),
        ).fetchall()
    return {"items": [dict(row) for row in rows[:limit]], "next_cursor": rows[limit-1]["id"] if len(rows)>limit else None}


@router.post("/courses/{course_id}/enrollments")
def assign(course_id: int, body: Assignment, request: Request, user=Depends(require_role(*MANAGERS))):
    email = body.email.strip().lower()
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        student = conn.execute("SELECT id FROM users WHERE email=? AND role='student' AND active=1", (email,)).fetchone()
        if not student:
            raise HTTPException(404, {"code": "student_not_found"})
        _enroll(conn, course_id, student["id"], int(time.time()))
        record(conn, user, f"enrollment_assigned:{course_id}:{student['id']}")
        return {"user_id": student["id"], "active": True}


@router.delete("/courses/{course_id}/enrollments/{student_id}")
def revoke(course_id: int, student_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        count = conn.execute("UPDATE enrollments SET active=0,changed_at=? WHERE course_id=? AND user_id=? AND active=1",
                             (int(time.time()), course_id, student_id)).rowcount
        if not count:
            raise HTTPException(404, {"code": "active_enrollment_not_found"})
        record(conn, user, f"enrollment_revoked:{course_id}:{student_id}")
    return {"user_id": student_id, "active": False}


def _csv_rows(file):
    raw = file.file.read(128*1024+1)
    if len(raw) > 128*1024:
        raise HTTPException(413, {"code": "roster_too_large"})
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        if set(reader.fieldnames or []) != {"name", "email", "student_id"} or len(reader.fieldnames or []) != 3:
            raise ValueError("invalid headers")
        rows = list(reader)
    except (UnicodeError, csv.Error, ValueError):
        raise HTTPException(422, {"code": "invalid_roster_csv"}) from None
    if not 1 <= len(rows) <= 200:
        raise HTTPException(422, {"code": "roster_row_limit"})
    return rows


@router.post("/courses/{course_id}/enrollments/import")
def import_roster(course_id: int, request: Request, file: UploadFile = File(...), user=Depends(require_role(*MANAGERS))):
    db = request.app.state.db
    with db.connect() as conn:
        require_course(conn, user, course_id, manage=True)
    rows = _csv_rows(file)
    valid = []
    results = []
    seen = set()
    for line, row in enumerate(rows, start=2):
        name = (row.get("name") or "").strip()
        email = (row.get("email") or "").strip().lower()
        student_id = (row.get("student_id") or "").strip()
        if None in row or not (1<=len(name)<=100 and len(email)<=254 and EMAIL.fullmatch(email) and 1<=len(student_id)<=64):
            results.append({"line": line, "status": "skipped", "reason": "invalid_fields"})
        elif email in seen:
            results.append({"line": line, "status": "skipped", "reason": "duplicate_row"})
        else:
            valid.append((line, name, email))
            seen.add(email)

    now = int(time.time())
    with db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        existing = {}
        if seen:
            marks = ",".join("?" for _ in seen)
            existing = {row["email"]: row for row in conn.execute(
                f"SELECT id,email,role,active FROM users WHERE email IN ({marks})", tuple(seen))}
        for line, name, email in valid:
            current = existing.get(email)
            if current and (current["role"] != "student" or not current["active"]):
                results.append({"line": line, "status": "skipped", "reason": "account_not_active_student"})
                continue
            if current:
                student_id = current["id"]
                result = {"line": line, "status": "assigned", "user_id": student_id}
            else:
                student_id = conn.execute(
                    "INSERT INTO users(name,email,password,role,active,created_at) VALUES(?,?,?,'student',0,?)",
                    (name, email, _dummy_hash(), now),
                ).lastrowid
                result = {"line": line, "status": "invited", "user_id": student_id, "activation_code": _invite(conn, student_id, now)}
            _enroll(conn, course_id, student_id, now)
            results.append(result)
        record(conn, user, f"enrollment_imported:{course_id}")
    return {"items": sorted(results, key=lambda item: item["line"])}


@router.post("/courses/{course_id}/enrollments/{student_id}/invite")
def renew_invite(course_id: int, student_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        pending = conn.execute(
            "SELECT u.id FROM users u JOIN enrollments e ON e.user_id=u.id JOIN account_invites i ON i.user_id=u.id "
            "WHERE e.course_id=? AND e.active=1 AND u.id=? AND u.role='student' AND u.active=0",
            (course_id, student_id),
        ).fetchone()
        if not pending:
            raise HTTPException(404, {"code": "pending_invitation_not_found"})
        return {"activation_code": _invite(conn, student_id, int(time.time()))}


@router.post("/auth/activate")
def activate(body: Activation, request: Request):
    db = request.app.state.db
    digest = _digest(body.code)
    with db.connect() as conn:
        found = conn.execute("SELECT user_id FROM account_invites WHERE digest=? AND expires>?", (digest, int(time.time()))).fetchone()
    if not found:
        raise HTTPException(400, {"code": "invalid_invitation"})
    derived = _password_hash(body.password)
    now = int(time.time())
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT u.* FROM users u JOIN account_invites i ON i.user_id=u.id "
            "WHERE i.digest=? AND i.expires>? AND u.active=0 AND u.role='student'", (digest, now),
        ).fetchone()
        if not row:
            raise HTTPException(400, {"code": "invalid_invitation"})
        conn.execute("UPDATE users SET password=?,active=1 WHERE id=?", (derived, row["id"]))
        conn.execute("DELETE FROM account_invites WHERE user_id=?", (row["id"],))
        credential, expires = _session(conn, row["id"], request.app.state.settings.session_hours)
        record(conn, public_user(row), "account_activated")
        return {"access_token": credential, "token_type": "bearer", "expires_at": expires, "user": public_user(row)}
