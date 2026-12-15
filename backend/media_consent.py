"""Explicit original-course media consent and withdrawal."""
import time

from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field

from backend.courses import MANAGERS,require_course,record
from backend.session import require_role

router=APIRouter(prefix="/courses/{course_id}",tags=["media consent"])
TERMS_VERSION=1
TERMS="確認有權使用原課程的影像與原音，並同意自動選段、重新編排與發布。可撤回；撤回後停止新工作並下架此類成品。"


def recut_allowed(conn,course_id):
    return bool(conn.execute("SELECT 1 FROM media_consents WHERE course_id=? AND granted=1 AND terms_version=?",(course_id,TERMS_VERSION)).fetchone())


@router.get("/media-consent")
def get_consent(course_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.snapshot() as conn:
        require_course(conn,user,course_id,manage=True)
        row=conn.execute("SELECT * FROM media_consents WHERE course_id=?",(course_id,)).fetchone()
        return {"terms":TERMS,"terms_version":TERMS_VERSION,"granted":recut_allowed(conn,course_id),
                "updated_at":row["updated_at"] if row else None}


class Consent(BaseModel):
    terms_version:int=Field(ge=1)
    granted:bool


@router.put("/media-consent")
def set_consent(course_id:int,body:Consent,request:Request,user=Depends(require_role(*MANAGERS))):
    if body.terms_version!=TERMS_VERSION:
        raise HTTPException(409,{"code":"consent_terms_changed"})
    now=int(time.time())
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        conn.execute("""INSERT INTO media_consents(course_id,terms_version,granted,actor_id,updated_at) VALUES(?,?,?,?,?)
            ON CONFLICT(course_id) DO UPDATE SET terms_version=excluded.terms_version,granted=excluded.granted,
              actor_id=excluded.actor_id,updated_at=excluded.updated_at""",
            (course_id,TERMS_VERSION,int(body.granted),user["id"],now))
        if not body.granted:
            conn.execute("UPDATE short_render_jobs SET status='failed',error='media_consent_withdrawn',updated_at=? WHERE course_id=? AND render_mode='recut' AND status IN ('pending','rendering')",(now,course_id))
            conn.execute("""INSERT OR IGNORE INTO youtube_cleanup(youtube_id)
                SELECT youtube_id FROM short_assets WHERE course_id=? AND production_mode='recut' AND youtube_id IS NOT NULL""",(course_id,))
            conn.execute("""UPDATE short_assets SET archived_at=?,archive_reason='授權已撤回',playable=0,
                review_version=review_version+1,updated_at=? WHERE course_id=? AND production_mode='recut' AND (archived_at IS NULL OR status='uploading')""",(now,now,course_id))
        record(conn,user,f"media_consent_{'granted' if body.granted else 'withdrawn'}:{course_id}")
    return {"terms_version":TERMS_VERSION,"granted":body.granted}
