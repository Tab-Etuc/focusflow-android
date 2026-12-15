import hashlib
import re
import shutil
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.courses import MANAGERS, record, require_course
from backend.session import get_user, require_role
from backend.web_support import get_media_user

router = APIRouter(prefix="/courses/{course_id}", tags=["videos"])
MAX_FILE = 500 * 1024**2
MAX_CHUNK = 8 * 1024**2
EXTENSIONS = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi"}


class UploadStart(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size: int = Field(gt=0, le=MAX_FILE)


class VideoSpec(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    upload_id: str | None = Field(default=None, max_length=64)
    youtube_url: str | None = Field(default=None, max_length=2048)
    authorized: bool = False
    publish_youtube: bool = False
    youtube_ai_disclosed: bool = False


class Batch(BaseModel):
    items: list[VideoSpec] = Field(min_length=1, max_length=10)


def storage_path(directory, storage_id):
    # Only server-generated IDs may become paths.
    if not re.fullmatch(r"[a-f0-9]{32}", storage_id or ""):
        raise ValueError("Invalid storage ID")
    return directory / "uploads" / storage_id


def youtube_id(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port:
            return None
        if parsed.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            if parsed.path == "/watch":
                video = parse_qs(parsed.query).get("v", [""])[0]
            elif parsed.path.startswith(("/shorts/", "/embed/")):
                video = parsed.path.split("/")[2]
            else:
                return None
        elif parsed.hostname == "youtu.be":
            video = parsed.path.strip("/")
        else:
            return None
        return video if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else None
    except ValueError:
        return None


def _upload(conn, user, course_id, upload_id):
    require_course(conn, user, course_id, manage=True)
    row = conn.execute("SELECT * FROM uploads WHERE id=? AND course_id=? AND owner_id=?",
                       (upload_id, course_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, {"code": "upload_not_found"})
    return row


def cleanup_media(db,directory):
    with db.transaction() as conn:
        conn.execute("DELETE FROM uploads WHERE claimed=0 AND created_at<?",(int(time.time())-86400,))
        identifiers=conn.execute("SELECT storage_id FROM media_cleanup ORDER BY created_at LIMIT 100").fetchall()
        for row in identifiers:
            identifier=row["storage_id"]
            referenced=conn.execute("SELECT 1 FROM videos WHERE storage_id=? UNION ALL SELECT 1 FROM uploads WHERE id=? LIMIT 1",
                                    (identifier,identifier)).fetchone()
            try:
                if not referenced:
                    storage_path(directory,identifier).unlink(missing_ok=True)
            except OSError:
                continue
            conn.execute("DELETE FROM media_cleanup WHERE storage_id=?",(identifier,))


def _file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _has_video_header(path):
    with path.open("rb") as stream:
        data = stream.read(32)
    return (data[4:8] in {b"ftyp", b"moov", b"mdat", b"wide"}
            or data.startswith(bytes.fromhex("1a45dfa3"))
            or (data.startswith(b"RIFF") and data[8:12] == b"AVI "))


@router.post("/uploads", status_code=201)
def start_upload(course_id: int, body: UploadStart, request: Request, user=Depends(require_role(*MANAGERS))):
    if Path(body.filename).suffix.lower() not in EXTENSIONS:
        raise HTTPException(422, {"code": "unsupported_video_extension"})
    identifier = uuid.uuid4().hex
    path = storage_path(request.app.state.settings.data_dir, identifier)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        # Bound unfinished uploads to reduce accidental disk exhaustion.
        active = conn.execute("SELECT count(*) FROM uploads WHERE owner_id=? AND claimed=0 AND created_at>?",
                              (user["id"], int(time.time())-86400)).fetchone()[0]
        if active >= 20:
            raise HTTPException(429, {"code": "too_many_unclaimed_uploads"})
        reserved = conn.execute("SELECT COALESCE(sum(expected-received),0) FROM uploads WHERE claimed=0").fetchone()[0]
        if reserved + body.size + 256*1024**2 > shutil.disk_usage(path.parent).free:
            raise HTTPException(507, {"code": "insufficient_storage"})
        conn.execute("INSERT INTO uploads(id,course_id,owner_id,filename,expected,created_at) VALUES(?,?,?,?,?,?)",
                     (identifier, course_id, user["id"], Path(body.filename).name, body.size, int(time.time())))
        path.touch(mode=0o600, exist_ok=False)
    return {"id": identifier, "received": 0, "chunk_size": MAX_CHUNK}


@router.get("/uploads/{upload_id}")
def upload_status(course_id: int, upload_id: str, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.connect() as conn:
        row = _upload(conn, user, course_id, upload_id)
    return {"id": row["id"], "received": row["received"], "size": row["expected"], "complete": bool(row["digest"])}


def _write_chunk(db, directory, user, course_id, upload_id, offset, data):
    with db.transaction() as conn:
        row = _upload(conn, user, course_id, upload_id)
        if row["claimed"] or row["digest"]:
            raise HTTPException(409, {"code": "upload_complete"})
        if offset != row["received"]:
            raise HTTPException(409, {"code": "offset_mismatch", "received": row["received"]})
        received = offset + len(data)
        if received > row["expected"]:
            raise HTTPException(413, {"code": "upload_size_exceeded"})
        path = storage_path(directory, upload_id)
        if not path.exists() or path.stat().st_size < offset:
            raise HTTPException(409, {"code": "upload_file_missing"})
        if len(data) + 128*1024**2 > shutil.disk_usage(path.parent).free:
            raise HTTPException(507, {"code": "insufficient_storage"})
        with path.open("r+b") as stream:
            stream.truncate(offset)
            stream.seek(offset)
            stream.write(data)
            stream.flush()
        digest = None
        if received == row["expected"]:
            if not _has_video_header(path):
                with path.open("r+b") as stream:
                    stream.truncate(offset)
                raise HTTPException(422, {"code": "invalid_video_header"})
            digest = _file_digest(path)
        conn.execute("UPDATE uploads SET received=?,digest=? WHERE id=?", (received, digest, upload_id))
        return {"id": upload_id, "received": received, "complete": bool(digest)}


@router.put("/uploads/{upload_id}/chunks")
async def upload_chunk(course_id: int, upload_id: str, request: Request,
                       offset: int = Query(ge=0), user=Depends(require_role(*MANAGERS))):
    db = request.app.state.db
    with db.connect() as conn:
        _upload(conn, user, course_id, upload_id)
    data = bytearray()
    async for part in request.stream():
        if len(data)+len(part) > MAX_CHUNK:
            raise HTTPException(413, {"code": "chunk_too_large"})
        data.extend(part)
    if not data:
        raise HTTPException(422, {"code": "empty_chunk"})
    return await run_in_threadpool(_write_chunk, db, request.app.state.settings.data_dir, user, course_id, upload_id, offset, data)


def _video_source(conn, user, course_id, item):
    if not item.authorized:
        return None, "media_permission_required"
    if bool(item.upload_id) == bool(item.youtube_url):
        return None, "choose_one_source"
    if item.youtube_url:
        if item.publish_youtube:
            return None, "youtube_publish_requires_local"
        identifier = youtube_id(item.youtube_url)
        if not identifier:
            return None, "invalid_youtube_url"
        return ("youtube", "youtube:"+identifier, None, identifier), None
    row = conn.execute("SELECT * FROM uploads WHERE id=? AND course_id=? AND owner_id=?",
                       (item.upload_id, course_id, user["id"])).fetchone()
    if not row or not row["digest"] or row["claimed"]:
        return None, "upload_incomplete_or_claimed"
    return ("local", "sha256:"+row["digest"], row["id"], None), None


@router.post("/video-batches", status_code=201)
def create_batch(course_id: int, body: Batch, request: Request, user=Depends(require_role(*MANAGERS))):
    now = int(time.time())
    with request.app.state.db.transaction() as conn:
        require_course(conn, user, course_id, manage=True)
        batch_id = conn.execute("INSERT INTO video_batches(course_id,owner_id,created_at) VALUES(?,?,?)",
                                (course_id,user["id"],now)).lastrowid
        for item in body.items:
            title = item.title.strip()
            source, error = _video_source(conn, user, course_id, item)
            video_id = None
            if not title:
                error = "title_required"
            if not error:
                kind, key, storage_id, yt_id = source
                duplicate = conn.execute(
                    "SELECT 1 FROM course_videos cv JOIN videos v ON v.id=cv.video_id WHERE cv.course_id=? AND v.source_key=?",
                    (course_id, key),
                ).fetchone()
                if duplicate:
                    error = "duplicate_video"
                else:
                    existing = conn.execute("SELECT id FROM videos WHERE owner_id=? AND source_key=?", (user["id"], key)).fetchone()
                    if existing:
                        video_id = existing["id"]
                    else:
                        video_id = conn.execute(
                            "INSERT INTO videos(owner_id,title,source_kind,source_key,storage_id,youtube_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                            (user["id"], title, kind, key, storage_id, yt_id, now, now),
                        ).lastrowid
                        if storage_id:
                            conn.execute("UPDATE uploads SET claimed=1 WHERE id=?", (storage_id,))
                    conn.execute("INSERT INTO course_videos VALUES(?,?)", (course_id, video_id))
                    if kind == "local" and item.publish_youtube:
                        conn.execute(
                            """INSERT OR IGNORE INTO lecture_youtube_jobs(video_id,course_id,actor_id,ai_disclosed,created_at)
                               SELECT ?,?,?,?,? WHERE NOT EXISTS (
                                   SELECT 1 FROM lecture_youtube WHERE video_id=? AND status!='upload_failed')""",
                            (video_id, course_id, user["id"], int(item.youtube_ai_disclosed), now, video_id),
                        )
                    conn.execute("UPDATE courses SET revision=revision+1,updated_at=? WHERE id=?", (now, course_id))
            conn.execute("INSERT INTO video_batch_items(batch_id,video_id,title,error) VALUES(?,?,?,?)",
                         (batch_id, video_id, title or item.title, error))
        record(conn, user, f"video_batch_created:{batch_id}")
    return batch_detail(course_id, batch_id, request, user)


@router.get("/video-batches")
def list_batches(course_id: int, request: Request, before: int | None = Query(default=None, gt=0),
                 limit: int = Query(default=20, ge=1, le=100), user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.snapshot() as conn:
        require_course(conn, user, course_id, manage=True)
        batches = conn.execute(
            "WITH recent AS (SELECT id,created_at FROM video_batches "
            "WHERE course_id=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT ?) "
            "SELECT b.id,b.created_at,count(i.id) AS item_count,"
            "sum(CASE WHEN v.status='processing' THEN 1 ELSE 0 END) AS processing,"
            "sum(CASE WHEN v.status='queued' THEN 1 ELSE 0 END) AS queued,"
            "sum(CASE WHEN v.status='completed' THEN 1 ELSE 0 END) AS completed "
            "FROM recent b LEFT JOIN video_batch_items i ON i.batch_id=b.id "
            "LEFT JOIN videos v ON v.id=i.video_id GROUP BY b.id ORDER BY b.id DESC",
            (course_id, before, before, limit+1),
        ).fetchall()
    items = []
    for row in batches[:limit]:
        status = ("processing" if row["processing"] else "queued" if row["queued"] else
                  "completed" if row["completed"] == row["item_count"] else
                  "partial" if row["completed"] else "failed")
        items.append({"id":row["id"],"created_at":row["created_at"],"status":status,"item_count":row["item_count"]})
    return {"items":items,"next_cursor":items[-1]["id"] if len(batches)>limit else None}


@router.get("/video-batches/{batch_id}")
def batch_detail(course_id: int, batch_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.connect() as conn:
        require_course(conn, user, course_id, manage=True)
        batch = conn.execute("SELECT id,created_at FROM video_batches WHERE id=? AND course_id=?", (batch_id,course_id)).fetchone()
        if not batch:
            raise HTTPException(404, {"code": "batch_not_found"})
        items = [dict(row) for row in conn.execute(
            "SELECT i.id,i.video_id,i.title,COALESCE(i.error,v.error) AS error,"
            "COALESCE(v.status,'failed') AS status,COALESCE(v.attempt,0) AS attempt "
            "FROM video_batch_items i LEFT JOIN videos v ON v.id=i.video_id WHERE i.batch_id=? ORDER BY i.id", (batch_id,))]
    states = {item["status"] for item in items}
    status = ("processing" if "processing" in states else "queued" if "queued" in states else
              "partial" if len(states)>1 else next(iter(states), "failed"))
    return {**dict(batch), "status": status, "items": items}


def require_video(conn, user, course_id, video_id, *, manage=False):
    require_course(conn, user, course_id, manage=manage)
    row = conn.execute("SELECT v.*,ly.youtube_id AS playback_youtube_id FROM videos v JOIN course_videos cv ON cv.video_id=v.id LEFT JOIN lecture_youtube ly ON ly.video_id=v.id AND ly.status='uploaded' WHERE cv.course_id=? AND v.id=?",
                       (course_id, video_id)).fetchone()
    if not row or (user["role"] == "student" and row["status"] != "completed"):
        raise HTTPException(404, {"code": "video_not_found"})
    return row


def public_video(row):
    return {**{key: row[key] for key in ("id","title","source_kind","youtube_id","status","attempt","error","duration_ms","created_at")},
            "playback_youtube_id": row["playback_youtube_id"] if "playback_youtube_id" in row.keys() else None}


@router.get("/videos")
def list_videos(course_id: int, request: Request, user=Depends(get_user), after: int = Query(0,ge=0), limit: int = Query(30,ge=1,le=100)):
    with request.app.state.db.connect() as conn:
        require_course(conn, user, course_id)
        rows = conn.execute(
            "SELECT v.*,ly.youtube_id AS playback_youtube_id FROM videos v JOIN course_videos cv ON cv.video_id=v.id "
            "LEFT JOIN lecture_youtube ly ON ly.video_id=v.id AND ly.status='uploaded' "
            "WHERE cv.course_id=? AND v.id>? AND (?!='student' OR v.status='completed') ORDER BY v.id LIMIT ?",
            (course_id, after, user["role"], limit+1),
        ).fetchall()
    return {"items": [public_video(row) for row in rows[:limit]], "next_cursor": rows[limit-1]["id"] if len(rows)>limit else None}


@router.get("/videos/{video_id}")
def video_detail(course_id: int, video_id: int, request: Request, user=Depends(get_user)):
    with request.app.state.db.connect() as conn:
        return public_video(require_video(conn, user, course_id, video_id))


@router.get("/videos/{video_id}/media")
def media(course_id: int, video_id: int, request: Request, user=Depends(get_media_user)):
    with request.app.state.db.connect() as conn:
        row = require_video(conn, user, course_id, video_id)
        if row["source_kind"] != "local":
            raise HTTPException(404, {"code": "local_media_not_found"})
        path = storage_path(request.app.state.settings.data_dir, row["storage_id"])
        if not path.is_file():
            raise HTTPException(404, {"code": "local_media_not_found"})
    return FileResponse(path, media_type="application/octet-stream", headers={"Cache-Control":"private, no-store"})
