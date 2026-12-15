"""Cross-platform client delivery and short-lived, path-bound media access."""
import mimetypes
import re
import secrets
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from backend.courses import require_course
from backend.session import _digest, bearer, get_user, public_user

router = APIRouter(tags=["web client"])
DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
MEDIA = re.compile(r"/courses/([1-9][0-9]*)/(videos|short-assets)/([1-9][0-9]*)/media")
GRANT_SECONDS = 3600


class MediaRequest(BaseModel):
    path: str = Field(max_length=160)


@router.post("/web-media")
def media_grant(body: MediaRequest, request: Request,
                auth: HTTPAuthorizationCredentials = Depends(bearer),
                user=Depends(get_user)):
    match = MEDIA.fullmatch(body.path)
    if not match:
        raise HTTPException(422, {"code": "invalid_media_path"})
    course_id = int(match[1])
    if course_id >= 2**63 or int(match[3]) >= 2**63:
        raise HTTPException(422, {"code": "invalid_media_path"})
    grant = secrets.token_urlsafe(32)
    session = _digest(auth.credentials)
    now = int(time.time())
    db = request.app.state.db
    with db.transaction() as conn:
        require_course(conn, user, course_id)
        expires = conn.execute("SELECT expires FROM sessions WHERE token_hash=? AND expires>?", (session,now)).fetchone()
        if not expires:
            raise HTTPException(401, {"code": "session_invalid"})
        conn.execute("DELETE FROM web_media_grants WHERE expires<=?", (now,))
        # Bound the number of live grants per login, while allowing multiple open tabs.
        conn.execute("""DELETE FROM web_media_grants WHERE session_hash=? AND token_hash IN
                     (SELECT token_hash FROM web_media_grants WHERE session_hash=? ORDER BY expires DESC,rowid DESC LIMIT -1 OFFSET 31)""",
                     (session,session))
        expiry = min(now+GRANT_SECONDS, expires["expires"])
        conn.execute("INSERT INTO web_media_grants(token_hash,session_hash,path,expires) VALUES(?,?,?,?)",
                     (_digest(grant),session,body.path,expiry))
    return {"url": f"{body.path}?grant={grant}", "expires_at": expiry}


def get_media_user(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    # Native APK and existing clients keep their existing bearer authentication.
    if auth:
        return get_user(request, auth)
    grant = request.query_params.get("grant", "")
    if not 20 <= len(grant) <= 100 or not MEDIA.fullmatch(request.url.path):
        raise HTTPException(401, {"code": "authentication_required"})
    now = int(time.time())
    with request.app.state.db.connect() as conn:
        row = conn.execute(
            """SELECT u.id,u.name,u.email,u.role FROM web_media_grants g
               JOIN sessions s ON s.token_hash=g.session_hash JOIN users u ON u.id=s.user_id
               LEFT JOIN demo_student d ON d.user_id=u.id
               WHERE g.token_hash=? AND g.path=? AND g.expires>? AND s.expires>? AND u.active=1
               AND (d.user_id IS NULL OR u.role='student')""",
            (_digest(grant), request.url.path, now, now),
        ).fetchone()
    if not row:
        raise HTTPException(401, {"code": "media_grant_expired"})
    return public_user(row)


@router.get("/app", include_in_schema=False)
def app_redirect():
    return RedirectResponse("/app/")


@router.get("/admin", include_in_schema=False)
def admin_entry():
    return RedirectResponse("/app/?role=admin")


@router.get("/app/{asset:path}", include_in_schema=False)
def web_app(asset: str):
    target = (DIST / (asset or "index.html")).resolve()
    if not target.is_relative_to(DIST.resolve()) or not target.is_file():
        raise HTTPException(404, {"code": "web_client_not_built"})
    headers = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin",
               "Cache-Control": "no-cache", "X-Frame-Options": "DENY"}
    return FileResponse(target, media_type=mimetypes.guess_type(target.name)[0], headers=headers)
