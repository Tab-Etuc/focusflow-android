"""Persisted render queue; reuses the existing short asset review and playback."""
import json
import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.courses import MANAGERS, record, require_course
from backend.session import require_role
from backend.short_assets import current_script, job_list
from backend.short_scripts import enabled
from backend.short_render import RenderError, render, tutorial_beats
from backend.videos import storage_path
from backend.media_consent import recut_allowed
from backend.recut import select_clips,render_recut

router = APIRouter(prefix="/courses/{course_id}", tags=["short renders"])
STALE_SECONDS = 3600


class RenderRequest(BaseModel):
    version: int = Field(ge=1)
    ai_disclosed: bool
    consent: bool
    mode: Literal["synthetic","recut"]="synthetic"


@router.get("/short-renders")
def list_renders(course_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    enabled()
    with request.app.state.db.connect() as conn:
        require_course(conn, user, course_id, manage=True)
        return {"items": job_list(conn, course_id)}


@router.post("/short-scripts/{script_id}/render", status_code=202)
def enqueue(course_id: int, script_id: int, body: RenderRequest, request: Request,
            user=Depends(require_role(*MANAGERS))):
    enabled()
    if not body.ai_disclosed or not body.consent:
        raise HTTPException(422, {"code": "disclosure_and_consent_required"})
    db = request.app.state.db
    now = int(time.time())
    with db.transaction() as conn:
        course = require_course(conn, user, course_id, manage=True)
        current_script(conn, course_id, script_id, body.version, course["revision"])
        if body.mode=="recut" and not recut_allowed(conn,course_id):
            raise HTTPException(409,{"code":"recut_consent_required"})
        existing = conn.execute(
            "SELECT * FROM short_render_jobs WHERE script_id=? AND script_version=?",
            (script_id, body.version),
        ).fetchone()
        if existing and existing["status"] in ("pending", "rendering"):
            if existing["render_mode"]!=body.mode:
                raise HTTPException(409,{"code":"render_already_active"})
            return dict(existing)
        if existing and existing["status"] == "completed" and existing["asset_id"]:
            asset = conn.execute("SELECT status,archived_at FROM short_assets WHERE id=?", (existing["asset_id"],)).fetchone()
            if asset and asset["status"] != "rejected" and asset["archived_at"] is None and existing["render_mode"]==body.mode:
                return dict(existing)
        active = conn.execute("SELECT count(*) FROM short_render_jobs WHERE status IN ('pending','rendering')").fetchone()[0]
        if active >= 20:
            raise HTTPException(429, {"code": "render_queue_full"})
        if existing:
            identifier = existing["id"]
            conn.execute(
                "UPDATE short_render_jobs SET status='pending',asset_id=NULL,error=NULL,owner_id=?,render_mode=?,updated_at=? WHERE id=?",
                (user["id"], body.mode, now, identifier),
            )
        else:
            identifier = conn.execute(
                """INSERT INTO short_render_jobs(course_id,script_id,script_version,owner_id,render_mode,status,created_at,updated_at)
                   VALUES(?,?,?,?,?,'pending',?,?)""",
                (course_id, script_id, body.version, user["id"], body.mode, now, now),
            ).lastrowid
        record(conn, user, f"short_render_requested:{identifier}")
        return dict(conn.execute("SELECT * FROM short_render_jobs WHERE id=?", (identifier,)).fetchone())


def claim(db):
    now = int(time.time())
    with db.transaction() as conn:
        conn.execute(
            "UPDATE short_render_jobs SET status='failed',error='video_render_interrupted',updated_at=? WHERE status='rendering' AND updated_at<?",
            (now, now - STALE_SECONDS),
        )
        row = conn.execute(
            """UPDATE short_render_jobs SET status='rendering',attempt=attempt+1,updated_at=?
               WHERE id=(SELECT id FROM short_render_jobs WHERE status='pending' ORDER BY id LIMIT 1)
               RETURNING *""", (now,),
        ).fetchone()
        return dict(row) if row else None


def current_content(conn, job):
    row = conn.execute(
        """SELECT c.revision, v.content, v.revision AS evidence_revision, s.status, s.current_version
           FROM courses c JOIN short_scripts s ON s.course_id=c.id
           JOIN short_versions v ON v.script_id=s.id AND v.version=?
           JOIN users u ON u.id=? AND u.active=1
           WHERE c.id=? AND s.id=? AND (u.role='admin' OR (u.role='teacher' AND c.owner_id=u.id))""",
        (job["script_version"], job["owner_id"], job["course_id"], job["script_id"]),
    ).fetchone()
    if (not row or row["status"] != "approved" or row["current_version"] != job["script_version"]
            or row["revision"] != row["evidence_revision"]):
        raise RenderError("course_changed")
    if job["render_mode"]=="recut" and not recut_allowed(conn,job["course_id"]):
        raise RenderError("media_consent_withdrawn")
    return json.loads(row["content"])


def process_render(db, settings, renderer=render):
    if os.getenv("FOCUSFLOW_SHORTS_ENABLED", "1") != "1":
        return False
    job = claim(db)
    if not job:
        return False
    target = None
    try:
        with db.snapshot() as conn:
            script = current_content(conn, job)
            clips=select_clips(conn,settings,job)[1] if job["render_mode"]=="recut" else None
        with tempfile.TemporaryDirectory(prefix="short-job-", dir=settings.data_dir) as tmp:
            output = Path(tmp) / "short.mp4"
            if clips is not None:
                render_recut(clips,output)
            else:
                renderer(tutorial_beats(script), output, title=script["title"])
            identifier = uuid.uuid4().hex
            target = storage_path(settings.data_dir, identifier)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with db.transaction() as conn:
                # Check both the frozen course evidence and the worker's claim again.
                current_content(conn, job)
                active = conn.execute(
                    "SELECT 1 FROM short_render_jobs WHERE id=? AND status='rendering' AND attempt=?",
                    (job["id"], job["attempt"]),
                ).fetchone()
                if not active:
                    raise RenderError("video_render_interrupted")
                output.chmod(0o600)
                output.replace(target)
                now = int(time.time())
                asset = conn.execute(
                    """INSERT INTO short_assets(course_id,script_id,script_version,owner_id,storage_id,title,production_mode,status,review_version,created_at,updated_at)
                       VALUES(?,?,?,?,?,?,?,'uploaded',1,?,?)""",
                    (job["course_id"], job["script_id"], job["script_version"], job["owner_id"],
                     identifier, script["title"], job["render_mode"],now, now),
                ).lastrowid
                conn.execute("UPDATE short_render_jobs SET status='completed',asset_id=?,error=NULL,updated_at=? WHERE id=?",
                             (asset, now, job["id"]))
        return True
    except Exception as exc:
        if target:
            target.unlink(missing_ok=True)
        error = str(exc) if isinstance(exc, RenderError) else "video_render_failed"
        logging.getLogger(__name__).warning("Short rendering failed (%s)", error)
        with db.transaction() as conn:
            conn.execute(
                "UPDATE short_render_jobs SET status='failed',error=?,updated_at=? WHERE id=? AND status='rendering' AND attempt=?",
                (error, int(time.time()), job["id"], job["attempt"]),
            )
        return True
