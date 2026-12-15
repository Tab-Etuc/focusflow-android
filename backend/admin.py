import sqlite3
import time
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.auth import Registration, _password_hash
from backend.courses import record
from backend.notifications import unread_count
from backend.session import Role, get_user, require_role

router=APIRouter(tags=["administration"])


class ManagedUser(Registration):
    role: Role


class UserUpdate(BaseModel):
    name: str|None=Field(default=None,min_length=1,max_length=100)
    role: Role|None=None
    active: bool|None=None

    @field_validator("name")
    @classmethod
    def validate_name(cls,value):
        if value is not None and not value.strip():
            raise ValueError("Name required")
        return value.strip() if value else value


def public_admin(row):
    return {key:row[key] for key in ("id","name","email","role","active","created_at")}


def create_managed_user(db,body,actor=None):
    derived=_password_hash(body.password)
    try:
        with db.transaction() as conn:
            identifier=conn.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                                    (body.name,body.email,derived,body.role,int(time.time()))).lastrowid
            if actor:
                record(conn,actor,f"user_created:{identifier}")
            return public_admin(conn.execute("SELECT * FROM users WHERE id=?",(identifier,)).fetchone())
    except sqlite3.IntegrityError:
        raise HTTPException(409,{"code":"email_unavailable"}) from None


@router.post("/admin/users",status_code=201)
def create_user(body: ManagedUser,request: Request,actor=Depends(require_role("admin"))):
    return create_managed_user(request.app.state.db,body,actor)


@router.get("/admin/users")
def list_users(request: Request,actor=Depends(require_role("admin")),after: int=Query(0,ge=0),limit: int=Query(50,ge=1,le=100),
               role: Role|None=None,active: bool|None=None,search: str=Query("",max_length=100)):
    where=["id>?"]
    args=[after]
    if role:
        where.append("role=?")
        args.append(role)
    if active is not None:
        where.append("active=?")
        args.append(int(active))
    if search:
        where.append("(instr(lower(name),lower(?))>0 OR instr(lower(email),lower(?))>0)")
        args.extend([search,search])
    with request.app.state.db.snapshot() as conn:
        rows=conn.execute("SELECT id,name,email,role,active,created_at FROM users WHERE "+" AND ".join(where)+" ORDER BY id LIMIT ?",
                          (*args,limit+1)).fetchall()
    return {"items":[public_admin(row) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}


@router.patch("/admin/users/{identifier}")
def update_user(identifier: int,body: UserUpdate,request: Request,actor=Depends(require_role("admin"))):
    with request.app.state.db.transaction() as conn:
        row=conn.execute("SELECT * FROM users WHERE id=?",(identifier,)).fetchone()
        if not row:
            raise HTTPException(404,{"code":"user_not_found"})
        role=body.role or row["role"]
        active=row["active"] if body.active is None else int(body.active)
        if identifier==actor["id"] and (role!="admin" or not active):
            raise HTTPException(409,{"code":"cannot_disable_own_admin"})
        if role=="student" and conn.execute("SELECT 1 FROM courses WHERE owner_id=? LIMIT 1",(identifier,)).fetchone():
            raise HTTPException(409,{"code":"transfer_owned_courses_first"})
        if active and not row["active"] and conn.execute("SELECT 1 FROM account_invites WHERE user_id=?",(identifier,)).fetchone():
            raise HTTPException(409,{"code":"account_invitation_pending"})
        conn.execute("UPDATE users SET name=?,role=?,active=? WHERE id=?",
                     (body.name or row["name"],role,active,identifier))
        if role!=row["role"] or active!=row["active"]:
            conn.execute("DELETE FROM sessions WHERE user_id=?",(identifier,))
        record(conn,actor,f"user_updated:{identifier}")
        return public_admin(conn.execute("SELECT * FROM users WHERE id=?",(identifier,)).fetchone())


def _student_dashboard(conn,user,settings):
    identifier=user["id"]
    row=conn.execute(
        "SELECT count(DISTINCT c.id) AS courses,count(DISTINCT CASE WHEN v.status='completed' THEN cv.video_id||':'||c.id END) AS videos,"
        "count(DISTINCT CASE WHEN v.status='completed' AND p.completed_at IS NOT NULL THEN cv.video_id||':'||c.id END) AS completed "
        "FROM enrollments e JOIN courses c ON c.id=e.course_id LEFT JOIN course_videos cv ON cv.course_id=c.id "
        "LEFT JOIN videos v ON v.id=cv.video_id LEFT JOIN watch_progress p ON p.user_id=e.user_id AND p.course_id=c.id AND p.video_id=cv.video_id "
        "WHERE e.user_id=? AND e.active=1 AND c.status='published'",(identifier,),
    ).fetchone()
    day=datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d")
    asked=conn.execute("SELECT count(*) FROM question_usage WHERE user_id=? AND day=?",(identifier,day)).fetchone()[0]
    return {**dict(row),"questions_today":asked,"questions_limit":settings.daily_questions,"unread":unread_count(conn,user)}


def _manager_dashboard(conn,user,state):
    configured=state.ai.configured
    condition="1=1" if user["role"]=="admin" else "c.owner_id=?"
    args=() if user["role"]=="admin" else (user["id"],)
    counts=dict(conn.execute(f"SELECT count(*) AS courses,COALESCE(sum(c.status='published'),0) AS published FROM courses c WHERE {condition}",args).fetchone())
    counts["enrollments"]=conn.execute(
        f"SELECT count(*) FROM enrollments e JOIN courses c ON c.id=e.course_id WHERE {condition} AND e.active=1",args).fetchone()[0]
    counts["video_status"]={row["status"]:row["n"] for row in conn.execute(
        f"SELECT v.status,count(DISTINCT v.id) AS n FROM videos v JOIN course_videos cv ON cv.video_id=v.id JOIN courses c ON c.id=cv.course_id WHERE {condition} GROUP BY v.status",args)}
    counts["questions"]=conn.execute(
        f"SELECT count(*) FROM messages m JOIN conversations q ON q.id=m.conversation_id JOIN courses c ON c.id=q.course_id WHERE {condition}",args).fetchone()[0]
    counts["unread"]=unread_count(conn,user)
    if user["role"]=="admin":
        counts["users"]={row["role"]:row["n"] for row in conn.execute("SELECT role,count(*) AS n FROM users WHERE active=1 GROUP BY role")}
        counts["recent_events"]=[dict(row) for row in conn.execute(
            "SELECT a.id,a.action,a.created_at,u.name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 20")]
        counts["services"]={"database":"ready","llm":"configured" if configured["llm"] else "not_configured",
                            "embedding":"configured" if configured["embedding"] else "not_configured",
                            "line":"configured" if state.line.configured else "not_configured",
                            "youtube":"configured" if state.youtube.configured else "not_configured",
                            "smtp":"configured" if state.mailer.configured else "not_configured"}
    return counts


@router.get("/dashboard")
def dashboard(request: Request,user=Depends(get_user)):
    state=request.app.state
    with state.db.snapshot() as conn:
        result=_student_dashboard(conn,user,state.settings) if user["role"]=="student" else _manager_dashboard(conn,user,state)
    return {"role":user["role"],**result}
