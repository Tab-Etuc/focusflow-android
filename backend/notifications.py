import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.courses import record
from backend.session import get_user, require_role

router=APIRouter(tags=["notifications"])


class Announcement(BaseModel):
    title: str=Field(min_length=1,max_length=120)
    body: str=Field(min_length=1,max_length=2000)

    @field_validator("title","body")
    @classmethod
    def nonblank(cls,value):
        if not value.strip():
            raise ValueError("Content required")
        return value.strip()


def scope(user):
    condition="n.user_id=?"
    args=[user["id"]]
    if user["role"]=="student":
        condition+=(" AND (n.course_id IS NULL OR EXISTS(SELECT 1 FROM courses c JOIN enrollments e ON e.course_id=c.id "
                    "WHERE c.id=n.course_id AND c.status='published' AND e.user_id=n.user_id AND e.active=1))"
                    " AND (n.kind!='video_ready' OR EXISTS(SELECT 1 FROM course_videos cv JOIN videos v ON v.id=cv.video_id "
                    "WHERE cv.course_id=n.course_id AND cv.video_id=n.target_id AND v.status='completed'))")
    elif user["role"]=="teacher":
        condition+=" AND (n.course_id IS NULL OR EXISTS(SELECT 1 FROM courses c WHERE c.id=n.course_id AND c.owner_id=n.user_id))"
    return condition,args


def unread_count(conn,user):
    where,args=scope(user)
    return conn.execute(f"SELECT count(*) FROM notifications n WHERE {where} AND n.read_at IS NULL",args).fetchone()[0]


@router.get("/notifications")
def list_notifications(request: Request,user=Depends(get_user),before: int|None=Query(None,gt=0),limit: int=Query(30,ge=1,le=100)):
    where,args=scope(user)
    if before is not None:
        where+=" AND n.id<?"
        args.append(before)
    with request.app.state.db.snapshot() as conn:
        rows=conn.execute(f"SELECT n.id,n.course_id,n.title,n.body,n.kind,n.target_id,n.created_at,n.read_at FROM notifications n WHERE {where} ORDER BY n.id DESC LIMIT ?",
                          (*args,limit+1)).fetchall()
        unread=unread_count(conn,user)
    return {"items":[dict(row) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None,"unread":unread}


@router.post("/notifications/read-all")
def read_all(request: Request,user=Depends(get_user)):
    where,args=scope(user)
    with request.app.state.db.transaction() as conn:
        count=conn.execute(f"UPDATE notifications AS n SET read_at=? WHERE {where} AND read_at IS NULL",
                           (int(time.time()),*args)).rowcount
    return {"read":count}


@router.post("/notifications/{identifier}/read")
def read_one(identifier: int,request: Request,user=Depends(get_user)):
    where,args=scope(user)
    with request.app.state.db.transaction() as conn:
        count=conn.execute(f"UPDATE notifications AS n SET read_at=COALESCE(read_at,?) WHERE {where} AND id=?",
                           (int(time.time()),*args,identifier)).rowcount
        if not count:
            raise HTTPException(404,{"code":"notification_not_found"})
    return {"read":True}


@router.post("/admin/announcements",status_code=201)
def announce(body: Announcement,request: Request,user=Depends(require_role("admin"))):
    with request.app.state.db.transaction() as conn:
        count=conn.execute(
            "INSERT INTO notifications(user_id,title,body,kind,created_at) "
            "SELECT id,?,?,'announcement',? FROM users WHERE role='student' AND active=1",
            (body.title,body.body,int(time.time())),
        ).rowcount
        record(conn,user,"announcement_created")
    return {"recipients":count}
