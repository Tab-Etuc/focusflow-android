"""Optional unlisted lecture publication; original media remains access-controlled."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.ai import ProviderError
from backend.courses import MANAGERS, record
from backend.session import require_role
from backend.video_manage import owner_only
from backend.videos import require_video, storage_path

router=APIRouter(prefix="/courses/{course_id}/videos/{video_id}/youtube",tags=["lecture youtube"])


class Consent(BaseModel):
    consent: bool
    ai_disclosed: bool=False


@router.get("")
def status(course_id:int,video_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    state=request.app.state
    with state.db.connect() as conn:
        owner_only(require_video(conn,user,course_id,video_id,manage=True),user)
        row=conn.execute("SELECT * FROM lecture_youtube WHERE video_id=?",(video_id,)).fetchone()
        queued=conn.execute("SELECT 1 FROM lecture_youtube_jobs WHERE video_id=?",(video_id,)).fetchone()
        result=dict(row) if row else {"status":"queued" if queued else "not_uploaded"}
        return {**result,"configured":state.youtube.configured}


def claim_upload(conn,video,data_dir):
    if video["source_kind"]!="local" or video["status"]!="completed":
        raise HTTPException(409,{"code":"local_completed_video_required"})
    previous=conn.execute("SELECT status FROM lecture_youtube WHERE video_id=?",(video["id"],)).fetchone()
    if previous and previous["status"]!="upload_failed":
        raise HTTPException(409,{"code":"upload_not_retryable"})
    path=storage_path(data_dir,video["storage_id"])
    if not path.is_file():
        raise HTTPException(409,{"code":"source_file_missing"})
    conn.execute("INSERT INTO lecture_youtube(video_id,status,updated_at) VALUES(?,'uploading',?) "
                 "ON CONFLICT(video_id) DO UPDATE SET status='uploading',error=NULL,updated_at=excluded.updated_at",
                 (video["id"],int(time.time())))
    conn.execute("DELETE FROM lecture_youtube_jobs WHERE video_id=?",(video["id"],))
    return path


def finish_upload(db,youtube,video,path,disclosed):
    identifier=None
    try:
        identifier=youtube.upload(path,video["title"],"課程教材（教師授權上傳）。",disclosed)
        result,error="uploaded",None
    except ProviderError as exc:
        result,error=("upload_unknown" if exc.code=="youtube_upload_unknown" else "upload_failed"),exc.code
    except Exception:
        result,error="upload_unknown","youtube_upload_unknown"
    with db.transaction() as conn:
        changed=conn.execute("UPDATE lecture_youtube SET status=?,youtube_id=?,error=?,updated_at=? WHERE video_id=? AND status='uploading'",
                             (result,identifier,error,int(time.time()),video["id"])).rowcount
        if not changed:
            if identifier:
                conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(identifier,))
            return {"status":"removed"}
        return dict(conn.execute("SELECT * FROM lecture_youtube WHERE video_id=?",(video["id"],)).fetchone())


@router.post("")
def upload(course_id:int,video_id:int,body:Consent,request:Request,user=Depends(require_role(*MANAGERS))):
    if not body.consent:
        raise HTTPException(422,{"code":"youtube_consent_required"})
    state=request.app.state
    with state.db.transaction() as conn:
        video=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(video,user)
        if not state.youtube.configured:
            raise HTTPException(503,{"code":"youtube_not_configured"})
        path=claim_upload(conn,video,state.settings.data_dir)
        record(conn,user,f"lecture_youtube_upload:{video_id}")
    return finish_upload(state.db,state.youtube,video,path,body.ai_disclosed)


def process_queued_upload(db,settings,youtube):
    """Claim an explicitly consented local lecture after its indexing completes."""
    if not youtube.configured:
        return False
    with db.transaction() as conn:
        # Discard consent if the requesting manager or course association is no longer valid.
        conn.execute("""DELETE FROM lecture_youtube_jobs AS j WHERE NOT EXISTS(
            SELECT 1 FROM users u JOIN courses c ON c.id=j.course_id
            JOIN course_videos cv ON cv.course_id=c.id AND cv.video_id=j.video_id
            JOIN videos v ON v.id=j.video_id
            WHERE u.id=j.actor_id AND u.active=1 AND
            (u.role='admin' OR (u.role='teacher' AND c.owner_id=u.id AND v.owner_id=u.id)))""")
        row=conn.execute("""SELECT v.*,j.ai_disclosed,j.actor_id FROM lecture_youtube_jobs j
            JOIN videos v ON v.id=j.video_id
            WHERE v.source_kind='local' AND v.status='completed'
            ORDER BY j.created_at,j.video_id LIMIT 1""").fetchone()
        if row is None:
            return False
        try:
            path=claim_upload(conn,row,settings.data_dir)
        except HTTPException as exc:
            conn.execute("DELETE FROM lecture_youtube_jobs WHERE video_id=?",(row["id"],))
            if exc.detail["code"]=="source_file_missing":
                conn.execute("""INSERT INTO lecture_youtube(video_id,status,error,updated_at)
                    VALUES(?,'upload_failed','source_file_missing',?)
                    ON CONFLICT(video_id) DO UPDATE SET status='upload_failed',error=excluded.error,updated_at=excluded.updated_at""",
                    (row["id"],int(time.time())))
            return True
        record(conn,{"id":row["actor_id"]},f"lecture_youtube_auto_upload:{row['id']}")
    finish_upload(db,youtube,row,path,bool(row["ai_disclosed"]))
    return True
