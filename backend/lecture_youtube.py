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
    with request.app.state.db.connect() as conn:
        owner_only(require_video(conn,user,course_id,video_id,manage=True),user)
        row=conn.execute("SELECT * FROM lecture_youtube WHERE video_id=?",(video_id,)).fetchone()
        return dict(row) if row else {"status":"not_uploaded"}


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
        if video["source_kind"]!="local" or video["status"]!="completed":
            raise HTTPException(409,{"code":"local_completed_video_required"})
        previous=conn.execute("SELECT status FROM lecture_youtube WHERE video_id=?",(video_id,)).fetchone()
        if previous and previous["status"]!="upload_failed":
            raise HTTPException(409,{"code":"upload_not_retryable"})
        path=storage_path(state.settings.data_dir,video["storage_id"])
        if not path.is_file():
            raise HTTPException(409,{"code":"source_file_missing"})
        conn.execute("INSERT INTO lecture_youtube(video_id,status,updated_at) VALUES(?,'uploading',?) "
                     "ON CONFLICT(video_id) DO UPDATE SET status='uploading',error=NULL,updated_at=excluded.updated_at",
                     (video_id,int(time.time())))
        record(conn,user,f"lecture_youtube_upload:{video_id}")
    identifier=None
    try:
        identifier=state.youtube.upload(path,video["title"],"課程教材（教師授權上傳）。",body.ai_disclosed)
        result,error="uploaded",None
    except ProviderError as exc:
        result,error=("upload_unknown" if exc.code=="youtube_upload_unknown" else "upload_failed"),exc.code
    except Exception:
        result,error="upload_unknown","youtube_upload_unknown"
    with state.db.transaction() as conn:
        changed=conn.execute("UPDATE lecture_youtube SET status=?,youtube_id=?,error=?,updated_at=? WHERE video_id=? AND status='uploading'",
                             (result,identifier,error,int(time.time()),video_id)).rowcount
        if not changed:
            if identifier:
                conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(identifier,))
            return {"status":"removed"}
        return dict(conn.execute("SELECT * FROM lecture_youtube WHERE video_id=?",(video_id,)).fetchone())
