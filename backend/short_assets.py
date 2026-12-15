"""Reviewable short-video assets with explicit upload and publication states."""
import base64
import json
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.ai import ProviderError
from backend.courses import MANAGERS, record, require_course
from backend.session import get_user, require_role
from backend.short_scripts import enabled, lookup
from backend.videos import _upload, storage_path
from backend.web_support import get_media_user
from backend.processing import ProcessingError
from backend.worker import Transcriber

router=APIRouter(tags=["short assets"])


class Asset(BaseModel):
    version:int=Field(ge=1)
    title:str=Field(min_length=1,max_length=100)
    upload_id:str=Field(min_length=32,max_length=32)
    ai_disclosed:bool
    consent:bool


class Review(BaseModel):
    version:int=Field(ge=1)
    decision:Literal["approve","reject"]
    reason:str=Field(default="",max_length=1000)


def find_asset(conn,course_id,asset_id):
    row=conn.execute("SELECT * FROM short_assets WHERE id=? AND course_id=?",(asset_id,course_id)).fetchone()
    if not row:
        raise HTTPException(404,{"code":"short_asset_not_found"})
    return row


def public_asset(row):
    return {**dict(row),"status":"archived" if row["archived_at"] is not None else row["status"],
            "can_republish":row["status"]=="published" and row["published_at"] is not None and row["archived_at"] is not None}


def current_script(conn,course_id,script_id,version,revision):
    script=lookup(conn,course_id,script_id)
    if script["status"]!="approved" or script["current_version"]!=version:
        raise HTTPException(409,{"code":"script_not_approved"})
    approved=conn.execute("SELECT revision FROM short_versions WHERE script_id=? AND version=?",(script_id,version)).fetchone()
    if approved["revision"]!=revision:
        raise HTTPException(409,{"code":"course_changed"})
    return script


def job_list(conn, course_id):
    return [dict(row) for row in conn.execute(
        """SELECT j.id,j.script_id,j.script_version,j.status,j.error,j.asset_id,
                  s.topic,j.updated_at,j.render_mode
           FROM short_render_jobs j JOIN short_scripts s ON s.id=j.script_id
           WHERE j.course_id=? ORDER BY j.id DESC LIMIT 100""", (course_id,))]


@router.get("/courses/{course_id}/short-assets")
def list_assets(course_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    with request.app.state.db.snapshot() as conn:
        require_course(conn,user,course_id,manage=True)
        return {"items":[public_asset(row) for row in conn.execute(
            "SELECT * FROM short_assets WHERE course_id=? ORDER BY id DESC LIMIT 100",(course_id,))],
            "renders":job_list(conn,course_id)}


@router.post("/courses/{course_id}/short-scripts/{script_id}/assets",status_code=201)
def add_asset(course_id:int,script_id:int,body:Asset,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    if not body.ai_disclosed or not body.consent or not body.title.strip():
        raise HTTPException(422,{"code":"disclosure_and_consent_required"})
    state=request.app.state
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        current_script(conn,course_id,script_id,body.version,course["revision"])
        upload=_upload(conn,user,course_id,body.upload_id)
        if not upload["digest"] or upload["claimed"]:
            raise HTTPException(409,{"code":"upload_unavailable"})
        if not upload["filename"].lower().endswith(".mp4"):
            raise HTTPException(422,{"code":"short_mp4_required"})
        conn.execute("UPDATE uploads SET claimed=1 WHERE id=?",(body.upload_id,))
        asset_id=conn.execute(
            """INSERT INTO short_assets(course_id,script_id,script_version,owner_id,storage_id,title,status,review_version,created_at,updated_at)
               VALUES(?,?,?,?,?,?,'queued',1,?,?)""",
            (course_id,script_id,body.version,user["id"],body.upload_id,body.title.strip(),int(time.time()),int(time.time()))).lastrowid
        record(conn,user,f"short_asset_created:{asset_id}")
        return dict(find_asset(conn,course_id,asset_id))


@router.post("/courses/{course_id}/short-assets/{asset_id}/upload")
def upload_asset(course_id:int,asset_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    state=request.app.state
    if not state.youtube.configured:
        raise HTTPException(503,{"code":"youtube_not_configured"})
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        row=find_asset(conn,course_id,asset_id)
        current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
        if row["status"] not in ("queued","upload_failed") or row["archived_at"] is not None:
            raise HTTPException(409,{"code":"upload_not_retryable"})
        path=storage_path(state.settings.data_dir,row["storage_id"])
        if not path.exists():
            raise HTTPException(409,{"code":"upload_file_missing"})
        conn.execute("UPDATE short_assets SET status='uploading',error=NULL,review_version=review_version+1,updated_at=? WHERE id=?",(int(time.time()),asset_id))
    identifier=None
    try:
        identifier=state.youtube.upload(path,row["title"],"AI 輔助教學短影音；已由課程教師確認腳本。",True)
        status,error="uploaded",None
    except ProviderError as exc:
        status,error=("upload_unknown" if exc.code=="youtube_upload_unknown" else "upload_failed"),exc.code
    except Exception:
        status,error="upload_unknown","youtube_upload_unknown"
    with state.db.transaction() as conn:
        # Persist provider result even if the course was concurrently removed.
        changed=conn.execute("UPDATE short_assets SET status=?,youtube_id=?,error=?,updated_at=? WHERE id=? AND status='uploading' AND archived_at IS NULL",
                             (status,identifier,error,int(time.time()),asset_id)).rowcount
        if not changed:
            if identifier:
                conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(identifier,))
            # Withdrawal during upload must never turn an unreviewed asset into a published one.
            conn.execute("UPDATE short_assets SET status=?,youtube_id=?,error=?,updated_at=? WHERE id=? AND status='uploading' AND archived_at IS NOT NULL AND published_at IS NULL",
                         (status,identifier,error,int(time.time()),asset_id))
        current=conn.execute("SELECT * FROM short_assets WHERE id=? AND course_id=?",(asset_id,course_id)).fetchone()
        return public_asset(current) if current else {"status":"removed"}


@router.post("/courses/{course_id}/short-assets/{asset_id}/prepare-local")
def prepare_local(course_id:int,asset_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    """Explicitly prepare an uploaded MP4 for private, first-party playback."""
    enabled()
    state=request.app.state
    with state.db.connect() as conn:
        course=require_course(conn,user,course_id,manage=True)
        row=find_asset(conn,course_id,asset_id)
        current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
        if row["status"]!="queued" or row["archived_at"] is not None:
            raise HTTPException(409,{"code":"upload_not_retryable"})
        path=storage_path(state.settings.data_dir,row["storage_id"])
        if not path.is_file():
            raise HTTPException(409,{"code":"upload_file_missing"})
    # Probe the actual container outside the write transaction.
    try:
        Transcriber().duration(path)
    except ImportError:
        raise HTTPException(503,{"code":"media_probe_unavailable"}) from None
    except ProcessingError:
        raise HTTPException(422,{"code":"invalid_media"}) from None
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
        changed=conn.execute(
            """UPDATE short_assets SET status='uploaded',error=NULL,review_version=review_version+1,updated_at=?
               WHERE id=? AND course_id=? AND status='queued' AND review_version=? AND archived_at IS NULL""",
            (int(time.time()),asset_id,course_id,row["review_version"])).rowcount
        if not changed:
            raise HTTPException(409,{"code":"stale_asset_version"})
        record(conn,user,f"short_asset_local_ready:{asset_id}")
        return dict(find_asset(conn,course_id,asset_id))


@router.get("/courses/{course_id}/short-assets/{asset_id}/media")
def local_media(course_id:int,asset_id:int,request:Request,user=Depends(get_media_user)):
    enabled()
    state=request.app.state
    with state.db.connect() as conn:
        require_course(conn,user,course_id)
        row=find_asset(conn,course_id,asset_id)
        allowed=(row["status"]=="published" and row["playable"] and row["archived_at"] is None) if user["role"]=="student" else row["status"] in ("uploaded","published")
        if not allowed or row["youtube_id"] is not None:
            raise HTTPException(404,{"code":"local_media_not_found"})
        path=storage_path(state.settings.data_dir,row["storage_id"])
        if not path.is_file():
            raise HTTPException(404,{"code":"local_media_not_found"})
    return FileResponse(path,media_type="video/mp4",headers={"Cache-Control":"private, no-store"})


@router.post("/courses/{course_id}/short-assets/{asset_id}/review")
def review_asset(course_id:int,asset_id:int,body:Review,request:Request,user=Depends(require_role(*MANAGERS))):
    enabled()
    state=request.app.state
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        row=find_asset(conn,course_id,asset_id)
        if row["review_version"]!=body.version or row["status"]!="uploaded" or row["archived_at"] is not None:
            raise HTTPException(409,{"code":"stale_asset_version"})
        if body.decision=="approve":
            current_script(conn,course_id,row["script_id"],row["script_version"],course["revision"])
            revision=course["revision"]
        else:
            if not body.reason.strip():
                raise HTTPException(422,{"code":"reason_required"})
            conn.execute("UPDATE short_assets SET status='rejected',reason=?,playable=0,review_version=review_version+1,updated_at=? WHERE id=?",
                         (body.reason.strip(),int(time.time()),asset_id))
            if row["youtube_id"] is not None:
                conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(?)",(row["youtube_id"],))
            conn.execute("INSERT INTO notifications(user_id,course_id,title,body,kind,target_id,created_at) VALUES(?,?,?,?,?,?,?)",
                         (row["owner_id"],course_id,"短影音退回",body.reason.strip(),"short_rejected",asset_id,int(time.time())))
            record(conn,user,f"short_asset_reject:{asset_id}")
    if body.decision=="reject":
        if row["youtube_id"] is not None:
            try:
                state.youtube.private(row["youtube_id"])
            except ProviderError:
                with state.db.transaction() as conn:
                    conn.execute("UPDATE short_assets SET error='youtube_privacy_failed' WHERE id=?",(asset_id,))
            else:
                with state.db.transaction() as conn:
                    conn.execute("DELETE FROM youtube_cleanup WHERE youtube_id=?",(row["youtube_id"],))
        with state.db.connect() as conn:
            return dict(find_asset(conn,course_id,asset_id))
    if row["youtube_id"] is None:
        if not storage_path(state.settings.data_dir,row["storage_id"]).is_file():
            raise HTTPException(409,{"code":"upload_file_missing"})
    else:
        try:
            playable=state.youtube.playable(row["youtube_id"])
        except ProviderError:
            raise HTTPException(503,{"code":"youtube_status_failed"}) from None
        if not playable:
            raise HTTPException(409,{"code":"youtube_not_playable"})
    with state.db.transaction() as conn:
        course=require_course(conn,user,course_id,manage=True)
        if course["revision"]!=revision:
            raise HTTPException(409,{"code":"course_changed"})
        changed=conn.execute("UPDATE short_assets SET status='published',playable=1,published_at=?,checked_at=?,review_version=review_version+1,updated_at=? WHERE id=? AND status='uploaded' AND review_version=?",
                            (int(time.time()),int(time.time()),int(time.time()),asset_id,body.version)).rowcount
        if not changed:
            raise HTTPException(409,{"code":"stale_asset_version"})
        record(conn,user,f"short_asset_approve:{asset_id}")
        return dict(find_asset(conn,course_id,asset_id))


def decode_cursor(cursor):
    if not cursor:
        return 2**62,2**62
    try:
        if len(cursor)>100:
            raise ValueError
        values=json.loads(base64.urlsafe_b64decode(cursor+"="*((-len(cursor))%4)))
        if len(values)!=2 or any(type(x) is not int or x<0 or x>=2**62 for x in values):
            raise ValueError
        return tuple(values)
    except (ValueError,TypeError):
        raise HTTPException(422,{"code":"invalid_cursor"}) from None


@router.get("/shorts")
def wall(request:Request,cursor:str|None=None,limit:int=Query(20,ge=1,le=50),user=Depends(require_role("student"))):
    enabled()
    ts,identifier=decode_cursor(cursor)
    with request.app.state.db.snapshot() as conn:
        rows=conn.execute("""SELECT a.id,a.title,a.youtube_id,a.published_at,a.course_id,c.name AS course_name
            FROM short_assets a JOIN courses c ON c.id=a.course_id
            JOIN enrollments e ON e.course_id=c.id AND e.user_id=? AND e.active=1
            WHERE c.status='published' AND a.status='published' AND a.playable=1 AND a.archived_at IS NULL
            AND a.published_at IS NOT NULL
            AND (a.published_at<? OR (a.published_at=? AND a.id<?))
            ORDER BY a.published_at DESC,a.id DESC LIMIT ?""",(user["id"],ts,ts,identifier,limit+1)).fetchall()
    next_cursor=None
    if len(rows)>limit:
        last=rows[limit-1]
        next_cursor=base64.urlsafe_b64encode(json.dumps([last["published_at"],last["id"]]).encode()).decode().rstrip("=")
    return {"items":[dict(row) for row in rows[:limit]],"next_cursor":next_cursor}


def maintain_youtube(db,youtube):
    """Bounded privacy cleanup and playable-state refresh, invoked by worker."""
    if not youtube.configured:
        return
    with db.transaction() as conn:
        conn.execute("UPDATE lecture_youtube SET status='upload_unknown',error='youtube_upload_unknown',updated_at=? WHERE status='uploading' AND updated_at<?",(int(time.time()),int(time.time())-1800))
        conn.execute("INSERT OR IGNORE INTO youtube_cleanup(youtube_id) SELECT youtube_id FROM short_assets WHERE status='uploading' AND archived_at IS NOT NULL AND youtube_id IS NOT NULL AND updated_at<?",(int(time.time())-1800,))
        conn.execute("UPDATE short_assets SET status='published',playable=0,error='youtube_privacy_pending',updated_at=? WHERE status='uploading' AND archived_at IS NOT NULL AND published_at IS NOT NULL AND updated_at<?",(int(time.time()),int(time.time())-1800))
        conn.execute("UPDATE short_assets SET status='upload_unknown',error='youtube_upload_unknown',updated_at=? WHERE status='uploading' AND (archived_at IS NULL OR published_at IS NULL) AND updated_at<?",
                     (int(time.time()),int(time.time())-1800))
        cleanup=conn.execute("SELECT youtube_id FROM youtube_cleanup ORDER BY attempted_at LIMIT 5").fetchall()
        published=conn.execute("SELECT id,youtube_id FROM short_assets WHERE status='published' AND archived_at IS NULL AND youtube_id IS NOT NULL AND checked_at<? ORDER BY checked_at LIMIT 5",(int(time.time())-600,)).fetchall()
    for item in cleanup:
        identifier=item["youtube_id"]
        try:
            youtube.private(identifier)
        except ProviderError:
            with db.transaction() as conn:
                conn.execute("UPDATE youtube_cleanup SET attempted_at=? WHERE youtube_id=?",(int(time.time()),identifier))
        else:
            with db.transaction() as conn:
                conn.execute("DELETE FROM youtube_cleanup WHERE youtube_id=?",(identifier,))
                conn.execute("UPDATE short_assets SET error=NULL WHERE youtube_id=? AND (status='rejected' OR archived_at IS NOT NULL)",(identifier,))
    for item in published:
        try:
            playable=youtube.playable(item["youtube_id"])
        except ProviderError:
            playable=False
        with db.transaction() as conn:
            conn.execute("UPDATE short_assets SET playable=?,checked_at=? WHERE id=? AND status='published' AND archived_at IS NULL AND youtube_id=?",
                         (int(playable),int(time.time()),item["id"],item["youtube_id"]))
