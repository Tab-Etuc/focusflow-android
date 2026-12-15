import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.courses import MANAGERS, record, require_course
from backend.processing import MAX_VIDEO_MS, ProcessingError, parse_captions
from backend.session import require_role
from backend.videos import cleanup_media, require_video, storage_path

router = APIRouter(prefix="/courses/{course_id}/videos", tags=["video management"])


class Captions(BaseModel):
    content: str = Field(min_length=1,max_length=2_000_000)
    duration_ms: int = Field(gt=0,le=MAX_VIDEO_MS)


def owner_only(row,user):
    if user["role"]!="admin" and row["owner_id"]!=user["id"]:
        raise HTTPException(403,{"code":"video_owner_required"})


def bump(conn,video_id):
    conn.execute("UPDATE courses SET revision=revision+1,updated_at=? WHERE id IN (SELECT course_id FROM course_videos WHERE video_id=?)",
                 (int(time.time()),video_id))


@router.put("/{video_id}/captions")
def set_captions(course_id: int,video_id: int,body: Captions,request: Request,user=Depends(require_role(*MANAGERS))):
    try:
        spans=parse_captions(body.content)
        if max(span.end_ms for span in spans)>body.duration_ms:
            raise ProcessingError("transcript_exceeds_duration")
    except ProcessingError as error:
        raise HTTPException(422,{"code":str(error)}) from None
    with request.app.state.db.transaction() as conn:
        row=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(row,user)
        if row["status"]=="processing":
            raise HTTPException(409,{"code":"video_processing"})
        now=int(time.time())
        conn.execute("INSERT INTO video_captions(video_id,content,duration_ms,updated_at) VALUES(?,?,?,?) "
                     "ON CONFLICT(video_id) DO UPDATE SET content=excluded.content,duration_ms=excluded.duration_ms,updated_at=excluded.updated_at",
                     (video_id,body.content,body.duration_ms,now))
        conn.execute("DELETE FROM transcript_checkpoints WHERE video_id=?",(video_id,))
        conn.execute("UPDATE videos SET status='queued',error=NULL,updated_at=? WHERE id=?", (now,video_id))
        bump(conn,video_id)
        record(conn,user,f"captions_updated:{video_id}")
    return {"status":"queued"}


@router.post("/{video_id}/retry")
def retry(course_id: int,video_id: int,request: Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        row=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(row,user)
        if row["status"]!="failed":
            raise HTTPException(409,{"code":"only_failed_video_can_retry"})
        if row["source_kind"]=="local" and not storage_path(request.app.state.settings.data_dir,row["storage_id"]).is_file():
            raise HTTPException(409,{"code":"source_file_missing"})
        conn.execute("UPDATE videos SET status='queued',error=NULL,updated_at=? WHERE id=?", (int(time.time()),video_id))
        record(conn,user,f"video_retry:{video_id}")
    return {"status":"queued"}


@router.post("/{video_id}/attach")
def attach(course_id: int,video_id: int,request: Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        row=conn.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
        if not row:
            raise HTTPException(404,{"code":"video_not_found"})
        owner_only(row,user)
        duplicate=conn.execute("SELECT v.id FROM course_videos cv JOIN videos v ON v.id=cv.video_id WHERE cv.course_id=? AND v.source_key=?",
                               (course_id,row["source_key"])).fetchone()
        if duplicate and duplicate["id"]!=video_id:
            raise HTTPException(409,{"code":"duplicate_video"})
        if not duplicate:
            conn.execute("INSERT INTO course_videos VALUES(?,?)", (course_id,video_id))
            bump(conn,video_id)
            record(conn,user,f"video_attached:{course_id}:{video_id}")
    return {"attached":True}


@router.delete("/{video_id}/attach",status_code=204)
def detach(course_id: int,video_id: int,request: Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_video(conn,user,course_id,video_id,manage=True)
        conn.execute("DELETE FROM course_videos WHERE course_id=? AND video_id=?", (course_id,video_id))
        conn.execute("UPDATE courses SET revision=revision+1,updated_at=? WHERE id=?", (int(time.time()),course_id))
        record(conn,user,f"video_detached:{course_id}:{video_id}")
    return Response(status_code=204)


@router.delete("/{video_id}",status_code=204)
def delete(course_id: int,video_id: int,request: Request,user=Depends(require_role(*MANAGERS))):
    return delete_video(request,user,video_id,course_id)


def delete_video(request,user,video_id,course_id=None):
    path=None
    with request.app.state.db.transaction() as conn:
        if course_id is None:
            if user["role"] != "admin":
                raise HTTPException(403,{"code":"admin_required"})
            row=conn.execute("SELECT * FROM videos WHERE id=?",(video_id,)).fetchone()
            if row is None:
                raise HTTPException(404,{"code":"video_not_found"})
        else:
            row=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(row,user)
        if user["role"]!="admin" and conn.execute(
            "SELECT 1 FROM course_videos cv JOIN courses c ON c.id=cv.course_id WHERE cv.video_id=? AND c.owner_id!=?",
            (video_id,user["id"]),
        ).fetchone():
            raise HTTPException(409,{"code":"video_shared_with_other_teacher"})
        if row["status"]=="processing":
            raise HTTPException(409,{"code":"video_processing"})
        bump(conn,video_id)
        if row["storage_id"]:
            path=storage_path(request.app.state.settings.data_dir,row["storage_id"])
            conn.execute("DELETE FROM uploads WHERE id=?", (row["storage_id"],))
        conn.execute("UPDATE video_batch_items SET error='video_deleted' WHERE video_id=?", (video_id,))
        conn.execute("DELETE FROM videos WHERE id=?", (video_id,))
        record(conn,user,f"video_deleted:{video_id}")
    if path:
        cleanup_media(request.app.state.db,request.app.state.settings.data_dir)
    return Response(status_code=204)
