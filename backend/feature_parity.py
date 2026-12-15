"""Feature parity: course FAQ, learning analytics and administrator media operations."""
import json
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.courses import MANAGERS, record, require_course
from backend.retrieval import citation_map
from backend.session import get_user, require_role
from backend.video_manage import delete_video
from backend.config import external_env

router = APIRouter(tags=["course analytics and operations"])


@router.get("/courses/{course_id}/faqs")
def course_faqs(course_id: int, request: Request, limit: int = Query(20, ge=1, le=100),
                user=Depends(get_user)):
    state = request.app.state
    with state.db.snapshot() as conn:
        course = require_course(conn, user, course_id)
        rows = conn.execute(
            """SELECT f.question, f.answer, f.citation_ids, f.created_at,
                      f.hit_count
               FROM faq_cache f
               WHERE f.course_id=? AND f.revision=? AND f.embedding_model=? AND f.llm_model=?
               ORDER BY hit_count DESC,f.created_at DESC,f.question LIMIT ?""",
            (course_id, course["revision"], state.ai.settings.embedding_model,
             state.ai.settings.llm_model, limit),
        ).fetchall()
        evidence = citation_map(conn, course_id, [
            identifier for row in rows for identifier in json.loads(row["citation_ids"])
        ])
        items = [{"question": row["question"], "answer": row["answer"],
                  "hit_count": row["hit_count"], "created_at": row["created_at"],
                  "citations": [evidence[i] for i in json.loads(row["citation_ids"]) if i in evidence]}
                 for row in rows]
    return {"items": items}


@router.get("/courses/{course_id}/learning-stats")
def course_learning_stats(course_id: int, request: Request, user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.snapshot() as conn:
        require_course(conn, user, course_id, manage=True)
        counts = dict(conn.execute(
            """SELECT COUNT(DISTINCT cv.video_id) videos, COUNT(s.id) segments
               FROM course_videos cv LEFT JOIN segments s ON s.video_id=cv.video_id WHERE cv.course_id=?""",
            (course_id,)).fetchone())
        counts.update(dict(conn.execute(
            """SELECT COUNT(*) opened, COALESCE(SUM(completed_at IS NOT NULL),0) completed,
                      COALESCE(SUM(watched_ms),0) watched_ms
               FROM watch_progress WHERE course_id=?""", (course_id,)).fetchone()))
        counts["questions"] = conn.execute(
            "SELECT COUNT(*) FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE c.course_id=?",
            (course_id,)).fetchone()[0]
        questions = [dict(r) for r in conn.execute(
            """SELECT m.question,COUNT(*) count FROM messages m JOIN conversations c ON c.id=m.conversation_id
               WHERE c.course_id=? GROUP BY m.question ORDER BY count DESC,m.question LIMIT 10""",
            (course_id,))]
        segments = [dict(r) for r in conn.execute(
            """SELECT s.id,s.video_id,v.title,s.start_ms,s.end_ms,s.text,COUNT(*) count
               FROM messages m JOIN conversations c ON c.id=m.conversation_id
               JOIN json_each(m.citation_ids) j JOIN segments s ON s.id=j.value
               JOIN videos v ON v.id=s.video_id JOIN course_videos cv ON cv.video_id=v.id AND cv.course_id=c.course_id
               JOIN courses co ON co.id=c.course_id AND co.revision=m.revision
               WHERE c.course_id=? GROUP BY s.id ORDER BY count DESC,s.id LIMIT 10""", (course_id,))]
    return {**counts, "top_questions": questions, "top_segments": segments}


@router.get("/admin/video-library")
def admin_videos(request: Request, after: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
                 search: str = Query("", max_length=100), user=Depends(require_role("admin"))):
    with request.app.state.db.snapshot() as conn:
        rows = conn.execute(
            """WITH selected AS (
                 SELECT v.id,v.title,v.source_kind,v.status,v.duration_ms,v.owner_id,v.created_at
                 FROM videos v WHERE v.id>? AND instr(lower(v.title),lower(?))>0 ORDER BY v.id LIMIT ?
               )
               SELECT selected.*,u.name AS owner,
                 (SELECT COUNT(*) FROM segments s WHERE s.video_id=selected.id) segment_count,
                 (SELECT group_concat(c.name,'、') FROM course_videos cv JOIN courses c ON c.id=cv.course_id
                    WHERE cv.video_id=selected.id) course_names
               FROM selected JOIN users u ON u.id=selected.owner_id ORDER BY selected.id""",
            (after, search, limit+1),
        ).fetchall()
    return {"items": [dict(r) for r in rows[:limit]], "next_cursor": rows[limit-1]["id"] if len(rows)>limit else None}


@router.delete("/admin/video-library/{video_id}", status_code=204)
def admin_remove_video(video_id: int, request: Request, user=Depends(require_role("admin"))):
    return delete_video(request, user, video_id)


@router.get("/admin/learning-stats")
def admin_learning_stats(request: Request, days: int = Query(30, ge=1, le=365), user=Depends(require_role("admin"))):
    cutoff = int(time.time()) - days * 86400
    with request.app.state.db.snapshot() as conn:
        counts = dict(conn.execute(
            """SELECT COUNT(*) questions, COALESCE(SUM(source='line'),0) line_questions,
                      COALESCE(SUM(status IN ('answered','partial')),0) answered,
                      COALESCE(SUM(status='failed'),0) failed
               FROM messages WHERE created_at>=?""", (cutoff,)).fetchone())
        counts["web_questions"] = counts["questions"] - counts["line_questions"]
        counts.update(dict(conn.execute(
            """SELECT COUNT(*) unique_opened, COALESCE(SUM(completed_at IS NOT NULL),0) completed,
                      COALESCE(SUM(watched_ms),0) watched_ms FROM watch_progress WHERE last_open_at>=?""",
            (cutoff,)).fetchone()))
        events = [dict(r) for r in conn.execute(
            """SELECT CASE WHEN instr(action,':')>0 THEN substr(action,1,instr(action,':')-1)
                       ELSE action END AS event,COUNT(*) count
               FROM audit WHERE created_at>=? GROUP BY event ORDER BY count DESC,event LIMIT 50""", (cutoff,))]
        usage = [dict(r) for r in conn.execute(
            """SELECT provider,model,COUNT(*) calls,COUNT(prompt_tokens) reported_calls,
                      SUM(prompt_tokens) prompt_tokens,SUM(completion_tokens) completion_tokens
               FROM ai_usage WHERE created_at>=? GROUP BY provider,model ORDER BY calls DESC""", (cutoff,))]
    env=external_env()
    for row in usage:
        try:
            prefix="FOCUSFLOW_"+row["provider"].upper()
            input_rate=float(env.get(prefix+"_INPUT_USD_PER_MILLION") or "")
            output_rate=0.0 if row["provider"]=="embedding" else float(env.get(prefix+"_OUTPUT_USD_PER_MILLION") or "")
            import math
            if not all(math.isfinite(x) and x>=0 for x in (input_rate,output_rate)) or row["prompt_tokens"] is None or (row["provider"]=="llm" and row["completion_tokens"] is None):
                raise ValueError
            row["estimated_usd"]=(row["prompt_tokens"]*input_rate+(row["completion_tokens"] or 0)*output_rate)/1000000
        except (ValueError,TypeError):
            row["estimated_usd"]=None
    return {"days": days, **counts, "events": events, "ai_usage": usage}


class ResourceQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=100)


@router.post("/courses/{course_id}/extended-resources")
def extended_resources(course_id: int, body: ResourceQuestion, request: Request, user=Depends(get_user)):
    """Use a teacher-maintained public resource catalog; never fabricate links."""
    with request.app.state.db.snapshot() as conn:
        require_course(conn, user, course_id)
        rows = conn.execute("SELECT title,url,keywords FROM learning_resources WHERE course_id=? ORDER BY id LIMIT 500", (course_id,)).fetchall()
    query = body.question.casefold()
    ranked = []
    for row in rows:
        keywords = [x.strip().casefold() for x in row["keywords"].split(",") if len(x.strip())>=2]
        score = sum(len(word) for word in set(keywords) if word in query)
        if score:
            ranked.append((score, {"title":row["title"], "url":row["url"]}))
    return {"items":[item for _,item in sorted(ranked,key=lambda pair:-pair[0])[:5]],
            "configured":bool(rows)}


class ResourceEntry(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    url: str = Field(min_length=1,max_length=2048)
    keywords: str = Field(min_length=2,max_length=500)


@router.get("/courses/{course_id}/learning-resources")
def list_resources(course_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.snapshot() as conn:
        require_course(conn,user,course_id,manage=True)
        return {"items":[dict(r) for r in conn.execute(
            "SELECT id,title,url,keywords FROM learning_resources WHERE course_id=? ORDER BY id LIMIT 500",(course_id,))]}


@router.post("/courses/{course_id}/learning-resources",status_code=201)
def add_resource(course_id:int,body:ResourceEntry,request:Request,user=Depends(require_role(*MANAGERS))):
    from urllib.parse import urlsplit
    try:
        url=urlsplit(body.url)
        if url.scheme!="https" or not url.hostname or url.username or url.password or url.port not in (None,443):
            raise ValueError
    except ValueError:
        raise HTTPException(422,{"code":"invalid_resource_url"}) from None
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        if conn.execute("SELECT COUNT(*) FROM learning_resources WHERE course_id=?",(course_id,)).fetchone()[0]>=500:
            raise HTTPException(409,{"code":"resource_limit"})
        if conn.execute("SELECT 1 FROM learning_resources WHERE course_id=? AND url=?",(course_id,body.url)).fetchone():
            raise HTTPException(409,{"code":"duplicate_resource"})
        identifier=conn.execute("INSERT INTO learning_resources(course_id,title,url,keywords) VALUES(?,?,?,?)",
                                (course_id,body.title.strip(),body.url,body.keywords)).lastrowid
        record(conn,user,f"resource_added:{identifier}")
    return {"id":identifier}


@router.delete("/courses/{course_id}/learning-resources/{identifier}",status_code=204)
def remove_resource(course_id:int,identifier:int,request:Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        conn.execute("DELETE FROM learning_resources WHERE course_id=? AND id=?",(course_id,identifier))
    from fastapi.responses import Response
    return Response(status_code=204)


@router.get("/admin/integrations")
def integrations(request:Request,user=Depends(require_role("admin"))):
    state=request.app.state
    env=external_env()
    return {"services": {
        "LLM":state.ai.configured["llm"],"Embedding":state.ai.configured["embedding"],
        "LINE Messaging":state.line.configured,
        "LINE Login":state.line_login.configured,
        "LINE Rich Menu":bool(state.line.configured and env.get("LINE_BOUND_RICH_MENU_ID")),
        "YouTube OAuth":state.youtube.configured,"SMTP":state.mailer.configured,
        "多模態 Embedding":state.multimodal.configured
    }}


@router.post("/admin/integrations/test/{provider}")
def test_integration(provider:str,request:Request,user=Depends(require_role("admin"))):
    from backend.ai import ProviderError
    state=request.app.state
    try:
        if provider=="llm":
            result=state.ai.structured("Return JSON with ok=true.",{},"connection_test",{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"],"additionalProperties":False},32)
            if result.get("ok") is not True:
                raise ProviderError("invalid_llm_response")
        elif provider=="embedding":
            state.ai.embed(["FocusFlow connection test"])
        elif provider=="multimodal":
            state.multimodal.embed(text="FocusFlow connection test")
        else:
            raise HTTPException(404,{"code":"unknown_provider"})
    except ProviderError as exc:
        raise HTTPException(503,{"code":exc.code}) from None
    return {"ok":True}


@router.get("/admin/youtube-jobs")
def youtube_jobs(request:Request,user=Depends(require_role("admin"))):
    state=request.app.state
    with state.db.snapshot() as conn:
        lectures=[dict(r) for r in conn.execute("""SELECT l.video_id id,v.title,l.status,l.error,l.youtube_id
            FROM lecture_youtube l JOIN videos v ON v.id=l.video_id ORDER BY l.updated_at DESC LIMIT 100""")]
        shorts=[dict(r) for r in conn.execute("""SELECT id,title,status,error,youtube_id FROM short_assets
            WHERE youtube_id IS NOT NULL OR status IN ('uploading','upload_failed','upload_unknown') ORDER BY updated_at DESC LIMIT 100""")]
        queued=[dict(r) for r in conn.execute("""SELECT j.video_id id,v.title,'queued' status,NULL error,NULL youtube_id
            FROM lecture_youtube_jobs j JOIN videos v ON v.id=j.video_id ORDER BY j.created_at LIMIT 100""")]
        cleanup=[dict(r) for r in conn.execute("SELECT youtube_id,attempted_at FROM youtube_cleanup ORDER BY attempted_at LIMIT 100")]
    return {"configured":state.youtube.configured,"lectures":lectures,"shorts":shorts,"queued":queued,"cleanup":cleanup}


class YoutubeCheck(BaseModel):
    youtube_id:str=Field(pattern=r"^[A-Za-z0-9_-]{11}$")


@router.post("/admin/youtube-jobs/check")
def check_youtube(body:YoutubeCheck,request:Request,user=Depends(require_role("admin"))):
    from backend.ai import ProviderError
    state=request.app.state
    with state.db.snapshot() as conn:
        known=conn.execute("""SELECT 1 FROM lecture_youtube WHERE youtube_id=? UNION ALL SELECT 1 FROM short_assets WHERE youtube_id=?
            UNION ALL SELECT 1 FROM youtube_cleanup WHERE youtube_id=? LIMIT 1""",(body.youtube_id,)*3).fetchone()
    if not known:
        raise HTTPException(404,{"code":"unknown_youtube_video"})
    if not state.youtube.configured:
        raise HTTPException(503,{"code":"youtube_not_configured"})
    try:
        playable=state.youtube.playable(body.youtube_id)
    except ProviderError as exc:
        raise HTTPException(503,{"code":exc.code}) from None
    return {"playable":playable}


@router.post("/admin/youtube-jobs/retry-cleanup")
def retry_cleanup(body:YoutubeCheck,request:Request,user=Depends(require_role("admin"))):
    state=request.app.state
    if not state.youtube.configured:
        raise HTTPException(503,{"code":"youtube_not_configured"})
    with state.db.transaction() as conn:
        if not conn.execute("UPDATE youtube_cleanup SET attempted_at=0 WHERE youtube_id=?",(body.youtube_id,)).rowcount:
            raise HTTPException(404,{"code":"unknown_youtube_video"})
        record(conn,user,"youtube_cleanup_retry")
    return {"queued":True}
