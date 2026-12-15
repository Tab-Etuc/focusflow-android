"""Short publication lifecycle and protected previews."""
import time
import subprocess

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.ai import ProviderError
from backend.courses import MANAGERS, require_course, record
from backend.session import get_user, require_role
from backend.short_assets import enabled, find_asset, current_script, public_asset
from backend.videos import storage_path
from backend.media_consent import recut_allowed

router=APIRouter(prefix="/courses/{course_id}/short-assets",tags=["short lifecycle"])


class Publication(BaseModel):
    version:int=Field(ge=1)
    reason:str=Field(default="",max_length=1000)


@router.post("/{asset_id}/unpublish")
def unpublish(course_id:int,asset_id:int,body:Publication,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    db=request.app.state.db
    with db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        row=find_asset(conn,course_id,asset_id)
        if row["status"]!="published" or row["archived_at"] is not None or row["review_version"]!=body.version:
            raise HTTPException(409,{"code":"stale_asset_version"})
        now=int(time.time())
        conn.execute("UPDATE short_assets SET archived_at=?,archive_reason=?,playable=0,review_version=review_version+1,updated_at=? WHERE id=?",
                     (now,body.reason.strip(),now,asset_id))
        if row["youtube_id"]:
            conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(row["youtube_id"],))
        record(conn,user,f"short_unpublished:{asset_id}")
        return public_asset(find_asset(conn,course_id,asset_id))


@router.post("/{asset_id}/republish")
def republish(course_id:int,asset_id:int,body:Publication,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    state=request.app.state
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        row=find_asset(conn,course_id,asset_id)
        if row["status"]!="published" or row["published_at"] is None or row["archived_at"] is None or row["review_version"]!=body.version:
            raise HTTPException(409,{"code":"stale_asset_version"})
        current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
        if row["production_mode"]=="recut" and not recut_allowed(conn,course_id):
            raise HTTPException(409,{"code":"recut_consent_required"})
        if not row["youtube_id"]:
            if not storage_path(state.settings.data_dir,row["storage_id"]).is_file():
                raise HTTPException(409,{"code":"upload_file_missing"})
            conn.execute("UPDATE short_assets SET archived_at=NULL,archive_reason=NULL,playable=1,error=NULL,review_version=review_version+1,updated_at=? WHERE id=?",(int(time.time()),asset_id))
            record(conn,user,f"short_republished:{asset_id}")
            return public_asset(find_asset(conn,course_id,asset_id))
        if not state.youtube.configured:
            raise HTTPException(503,{"code":"youtube_not_configured"})
        if conn.execute("SELECT 1 FROM youtube_cleanup WHERE youtube_id=?",(row["youtube_id"],)).fetchone():
            raise HTTPException(409,{"code":"youtube_privacy_pending"})
        conn.execute("UPDATE short_assets SET status='uploading',review_version=review_version+1,updated_at=? WHERE id=?",(int(time.time()),asset_id))
        claimed_version=row["review_version"]+1
    error=None
    try:
        state.youtube.unlisted(row["youtube_id"])
        if not state.youtube.playable(row["youtube_id"]):
            error="youtube_not_playable"
    except ProviderError as exc:
        error=exc.code
    except Exception:
        error="youtube_privacy_failed"
    with state.db.transaction() as conn:
        current=conn.execute("SELECT * FROM short_assets WHERE id=? AND course_id=?",(asset_id,course_id)).fetchone()
        valid=bool(current and current["review_version"]==claimed_version and current["status"]=="uploading")
        if valid:
            try:
                course=require_course(conn,user,course_id,manage=True)
                current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
                if row["production_mode"]=="recut" and not recut_allowed(conn,course_id):
                    raise HTTPException(409,{"code":"recut_consent_required"})
            except HTTPException:
                error="course_changed"
        if not valid or error:
            conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(row["youtube_id"],))
            if valid or (current and current["status"]=="uploading" and current["review_version"]==claimed_version+1 and current["archived_at"] is not None and current["published_at"] is not None):
                conn.execute("UPDATE short_assets SET status='published',error=?,playable=0,updated_at=? WHERE id=?",
                             (error or "course_changed",int(time.time()),asset_id))
        else:
            conn.execute("UPDATE short_assets SET status='published',archived_at=NULL,archive_reason=NULL,playable=1,error=NULL,checked_at=?,updated_at=? WHERE id=?",
                         (int(time.time()),int(time.time()),asset_id))
            record(conn,user,f"short_republished:{asset_id}")
    if not valid or error:
        raise HTTPException(409,{"code":error or "stale_asset_version"})
    with state.db.snapshot() as conn:
        return public_asset(find_asset(conn,course_id,asset_id))


@router.get("/{asset_id}/thumbnail")
def thumbnail(course_id:int,asset_id:int,request:Request,user=Depends(get_user)):
    enabled()
    state=request.app.state
    with state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        row=find_asset(conn,course_id,asset_id)
        if user["role"]=="student" and (row["status"]!="published" or not row["playable"] or row["archived_at"] is not None):
            raise HTTPException(404,{"code":"short_asset_not_found"})
        if row["status"] not in ("uploaded","published"):
            raise HTTPException(404,{"code":"short_asset_not_found"})
        path=storage_path(state.settings.data_dir,row["storage_id"])
        if not path.is_file():
            raise HTTPException(404,{"code":"upload_file_missing"})
    try:
        import imageio_ffmpeg
        image=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-threads","1","-i",str(path),
            "-frames:v","1","-vf","scale=360:480:force_original_aspect_ratio=decrease","-f","image2pipe","-vcodec","mjpeg","-q:v","5","pipe:1"],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=10).stdout
        if not image or len(image)>500000:
            raise ValueError("Invalid thumbnail")
    except (ImportError,OSError,subprocess.SubprocessError,ValueError):
        raise HTTPException(404,{"code":"thumbnail_unavailable"}) from None
    return Response(image,media_type="image/jpeg",headers={"Cache-Control":"private, max-age=300"})
