"""Explicit course opt-in and short, session-bounded leases for offline materials."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict

from backend.courses import MANAGERS, record, require_course
from backend.session import _digest, bearer, get_user, require_role
from backend.videos import require_video, storage_path

router = APIRouter(prefix="/courses/{course_id}", tags=["offline"])
LEASE_SECONDS = 3600
MAX_SEGMENTS = 5000


class OfflinePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


def policy(conn, course_id):
    row = conn.execute("SELECT enabled,version FROM course_offline_policy WHERE course_id=?", (course_id,)).fetchone()
    return {"enabled":bool(row["enabled"]) if row else False,
            "version":row["version"] if row else 0, "lease_seconds":LEASE_SECONDS}


@router.get("/offline-policy")
def get_policy(course_id: int, request: Request, user=Depends(get_user)):
    with request.app.state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        return policy(conn,course_id)


@router.put("/offline-policy")
def set_policy(course_id: int, body: OfflinePolicy, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        current=policy(conn,course_id)
        if current["enabled"]!=body.enabled:
            conn.execute("INSERT INTO course_offline_policy(course_id,enabled,version) VALUES(?,?,1) "
                         "ON CONFLICT(course_id) DO UPDATE SET enabled=excluded.enabled,version=version+1",
                         (course_id,int(body.enabled)))
            record(conn,user,f"offline_policy:{course_id}:{int(body.enabled)}")
        return policy(conn,course_id)


@router.get("/videos/{video_id}/offline-lease")
def lease(course_id: int, video_id: int, request: Request, response: Response,
          include_transcript: bool=False, user=Depends(require_role("student")),
          authorization: HTTPAuthorizationCredentials=Depends(bearer)):
    state=request.app.state
    now=int(time.time())
    with state.db.snapshot() as conn:
        session=conn.execute("SELECT s.expires FROM sessions s JOIN users u ON u.id=s.user_id "
                             "WHERE s.token_hash=? AND s.user_id=? AND s.expires>? AND u.active=1 AND u.role='student'",
                             (_digest(authorization.credentials),user["id"],now)).fetchone()
        if not session:
            raise HTTPException(401,{"code":"session_invalid"})
        course=require_course(conn,user,course_id)
        video=require_video(conn,user,course_id,video_id)
        allowed=policy(conn,course_id)
        if not allowed["enabled"] or video["source_kind"]!="local":
            raise HTTPException(403,{"code":"offline_not_allowed"})
        path=storage_path(state.settings.data_dir,video["storage_id"])
        if not path.is_file():
            raise HTTPException(404,{"code":"local_media_not_found"})
        result={"owner_id":user["id"],"course_id":course_id,"video_id":video_id,
                "course_name":course["name"],"title":video["title"],
                "revision":course["revision"],"policy_version":allowed["version"],
                "attempt":video["attempt"],"duration_ms":video["duration_ms"],
                "size":path.stat().st_size,"digest":video["source_key"].removeprefix("sha256:"),
                "issued_at":now,"expires_at":min(session["expires"],now+LEASE_SECONDS)}
        if include_transcript:
            rows=conn.execute("SELECT id,start_ms,end_ms,text FROM segments WHERE video_id=? ORDER BY start_ms,id LIMIT ?",
                              (video_id,MAX_SEGMENTS+1)).fetchall()
            if len(rows)>MAX_SEGMENTS:
                raise HTTPException(422,{"code":"offline_transcript_too_large"})
            result["transcript"]=[dict(row) for row in rows]
    response.headers["Cache-Control"]="private, no-store"
    return result
