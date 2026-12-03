import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.session import get_user, require_role

router = APIRouter(prefix="/courses", tags=["courses"])
MANAGERS = ("teacher", "admin")
Status = Literal["draft", "published", "archived"]


class CourseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    status: Status = "draft"

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        if not value.strip():
            raise ValueError("Course name is required")
        return value.strip()


def require_course(conn, user, course_id, *, manage=False):
    course = conn.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        raise HTTPException(404, {"code": "course_not_found"})
    role = user["role"]
    if role == "admin" or (role == "teacher" and course["owner_id"] == user["id"]):
        return course
    if not manage and role == "student" and course["status"] == "published":
        enrolled = conn.execute(
            "SELECT 1 FROM enrollments WHERE course_id=? AND user_id=? AND active=1",
            (course_id, user["id"]),
        ).fetchone()
        if enrolled:
            return course
    raise HTTPException(404, {"code": "course_not_found"})


def record(conn, actor, action):
    conn.execute("INSERT INTO audit(actor_id,action,created_at) VALUES(?,?,?)",
                 (actor["id"], action, int(time.time())))


@router.get("")
def list_courses(request: Request, user=Depends(get_user), after: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100)):
    where = "c.id>?"
    args = [after]
    if user["role"] == "teacher":
        where += " AND c.owner_id=?"
        args.append(user["id"])
    elif user["role"] == "student":
        where += " AND c.status='published' AND EXISTS(SELECT 1 FROM enrollments e WHERE e.course_id=c.id AND e.user_id=? AND e.active=1)"
        args.append(user["id"])
    with request.app.state.db.connect() as conn:
        rows = conn.execute(f"SELECT c.* FROM courses c WHERE {where} ORDER BY c.id LIMIT ?", (*args, limit+1)).fetchall()
    return {"items": [dict(row) for row in rows[:limit]], "next_cursor": rows[limit-1]["id"] if len(rows)>limit else None}


@router.post("", status_code=201)
def create_course(body: CourseBody, request: Request, user=Depends(require_role(*MANAGERS))):
    now = int(time.time())
    with request.app.state.db.transaction() as conn:
        cursor = conn.execute(
            "INSERT INTO courses(owner_id,name,description,status,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (user["id"], body.name, body.description, body.status, now, now),
        )
        course_id = cursor.lastrowid
        record(conn, user, f"course_created:{course_id}")
        return dict(require_course(conn, user, course_id, manage=True))


@router.get("/{course_id}")
def course_detail(course_id: int, request: Request, user=Depends(get_user)):
    with request.app.state.db.connect() as conn:
        return dict(require_course(conn, user, course_id))


@router.put("/{course_id}")
def update_course(course_id: int, body: CourseBody, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        conn.execute("UPDATE courses SET name=?,description=?,status=?,revision=revision+1,updated_at=? WHERE id=?",
                     (body.name, body.description, body.status, int(time.time()), course_id))
        record(conn, user, f"course_updated:{course_id}")
        return dict(require_course(conn, user, course_id, manage=True))


@router.delete("/{course_id}", status_code=204)
def delete_course(course_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        conn.execute("DELETE FROM courses WHERE id=?", (course_id,))
        record(conn, user, f"course_deleted:{course_id}")
    return Response(status_code=204)
