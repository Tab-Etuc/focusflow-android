import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator

from backend.courses import record, require_course
from backend.qa import student_actor
from backend.session import get_user, require_role
from backend.videos import require_video

router=APIRouter(prefix="/courses/{course_id}",tags=["learning progress"])


class WatchedRange(BaseModel):
    start_ms: int=Field(ge=0)
    end_ms: int=Field(gt=0)

    @model_validator(mode="after")
    def valid_range(self):
        if not 0<self.end_ms-self.start_ms<=30000:
            raise ValueError("Report watched intervals of at most 30 seconds")
        return self


def open_video(conn,user,course_id,video_id,now):
    conn.execute(
        "INSERT INTO watch_progress(user_id,course_id,video_id,first_open_at,last_open_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(user_id,course_id,video_id) DO UPDATE SET last_open_at=excluded.last_open_at",
        (user["id"],course_id,video_id,now,now),
    )


@router.post("/videos/{video_id}/opened")
def opened(course_id: int,video_id: int,request: Request,user=Depends(require_role("student"))):
    with request.app.state.db.transaction() as conn:
        user=student_actor(conn,user["id"])
        require_video(conn,user,course_id,video_id)
        open_video(conn,user,course_id,video_id,int(time.time()))
        record(conn,user,f"video_opened:{course_id}:{video_id}")
    return {"opened":True}


@router.post("/videos/{video_id}/progress")
def progress(course_id: int,video_id: int,body: WatchedRange,request: Request,user=Depends(require_role("student"))):
    with request.app.state.db.transaction() as conn:
        user=student_actor(conn,user["id"])
        video=require_video(conn,user,course_id,video_id)
        duration=video["duration_ms"]
        if not duration or body.start_ms>=duration or body.end_ms>duration+1000:
            raise HTTPException(422,{"code":"watch_range_exceeds_duration"})
        now=int(time.time())
        key=(user["id"],course_id,video_id)
        open_video(conn,user,course_id,video_id,now)
        start,end=body.start_ms,min(body.end_ms,duration)
        overlap=conn.execute(
            "SELECT min(start_ms),max(end_ms) FROM watch_ranges WHERE user_id=? AND course_id=? AND video_id=? AND start_ms<=? AND end_ms>=?",
            (*key,end,start),
        ).fetchone()
        if overlap[0] is not None:
            conn.execute(
                "DELETE FROM watch_ranges WHERE user_id=? AND course_id=? AND video_id=? AND start_ms<=? AND end_ms>=?",
                (*key,end,start),
            )
            start,end=min(start,overlap[0]),max(end,overlap[1])
        conn.execute("INSERT INTO watch_ranges VALUES(?,?,?,?,?)",(*key,start,end))
        watched=conn.execute("SELECT COALESCE(sum(end_ms-start_ms),0) FROM watch_ranges WHERE user_id=? AND course_id=? AND video_id=?",key).fetchone()[0]
        previous=conn.execute("SELECT completed_at FROM watch_progress WHERE user_id=? AND course_id=? AND video_id=?",key).fetchone()[0]
        completed=previous or (now if watched*5>=duration*4 else None)
        conn.execute("UPDATE watch_progress SET watched_ms=?,completed_at=? WHERE user_id=? AND course_id=? AND video_id=?",
                     (watched,completed,*key))
        if completed and not previous:
            record(conn,user,f"video_completed:{course_id}:{video_id}")
    return {"watched_ms":watched,"duration_ms":duration,"completed":bool(completed),"percent":min(100,round(100*watched/duration,1))}


@router.get("/progress")
def course_progress(course_id: int,request: Request,user=Depends(require_role("student"))):
    with request.app.state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        rows=conn.execute(
            "SELECT v.id AS video_id,v.title,v.duration_ms,COALESCE(p.watched_ms,0) AS watched_ms,p.completed_at "
            "FROM course_videos cv JOIN videos v ON v.id=cv.video_id LEFT JOIN watch_progress p "
            "ON p.course_id=cv.course_id AND p.video_id=v.id AND p.user_id=? "
            "WHERE cv.course_id=? AND v.status='completed' ORDER BY v.id",
            (user["id"],course_id),
        ).fetchall()
    completed=sum(row["completed_at"] is not None for row in rows)
    return {"total":len(rows),"completed":completed,"percent":round(100*completed/len(rows),1) if rows else 0,
            "items":[dict(row) for row in rows]}


@router.get("/videos/{video_id}/transcript")
def transcript(course_id: int,video_id: int,request: Request,user=Depends(get_user),after: int=Query(0,ge=0),limit: int=Query(100,ge=1,le=250)):
    with request.app.state.db.snapshot() as conn:
        require_video(conn,user,course_id,video_id)
        rows=conn.execute("SELECT id,start_ms,end_ms,text FROM segments WHERE video_id=? AND id>? ORDER BY id LIMIT ?",
                          (video_id,after,limit+1)).fetchall()
    return {"items":[dict(row) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}
