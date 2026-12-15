import asyncio
import json
import logging
import time
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials

from backend.ai import ProviderError
from backend.answer_stream import answer_preview
from backend.courses import MANAGERS, record, require_course
from backend.retrieval import ANSWER_SCHEMA, GENERAL_NOTICE, REFUSAL, SYSTEM, citation_map, has_evidence, normalize, retrieve, search_query, signature, validate_answer
from backend.session import bearer, get_user, require_role

router=APIRouter(prefix="/courses/{course_id}",tags=["course Q&A"])
TAIPEI=ZoneInfo("Asia/Taipei")
logger=logging.getLogger(__name__)


class Question(BaseModel):
    question: str=Field(min_length=1,max_length=50)
    request_id: str=Field(default_factory=lambda:uuid.uuid4().hex,min_length=8,max_length=128)

    @field_validator("question")
    @classmethod
    def nonblank(cls,value):
        if not value.strip() or "\ufffd" in value:
            raise ValueError("Invalid question")
        return value.strip()


def student_actor(conn,user_id):
    row=conn.execute("SELECT id,name,email,role FROM users WHERE id=? AND active=1 AND role='student'",(user_id,)).fetchone()
    if not row:
        raise HTTPException(403,{"code":"student_access_required"})
    return dict(row)


def conversation(conn,actor,course_id,conversation_id):
    course=require_course(conn,actor,course_id)
    row=conn.execute("SELECT * FROM conversations WHERE id=? AND course_id=? AND user_id=?",
                     (conversation_id,course_id,actor["id"])).fetchone()
    if not row:
        raise HTTPException(404,{"code":"conversation_not_found"})
    return course,row


def create_conversation(db,actor,course_id):
    with db.transaction() as conn:
        actor=student_actor(conn,actor["id"])
        require_course(conn,actor,course_id)
        identifier=conn.execute("INSERT INTO conversations(course_id,user_id,created_at) VALUES(?,?,?)",
                                (course_id,actor["id"],int(time.time()))).lastrowid
    return identifier


def _reserve_quota(conn,settings,user_id,message_id):
    now=datetime.now(TAIPEI)
    day=now.strftime("%Y-%m-%d")
    month=day[:7]
    daily=conn.execute("SELECT count(*) FROM question_usage WHERE user_id=? AND day=?",(user_id,day)).fetchone()[0]
    monthly=conn.execute("SELECT count(*) FROM question_usage WHERE user_id=? AND month=?",(user_id,month)).fetchone()[0]
    total=conn.execute("SELECT count(*) FROM question_usage WHERE month=?",(month,)).fetchone()[0]
    if daily>=settings.daily_questions or monthly>=settings.monthly_user_questions or total>=settings.monthly_total_questions:
        raise HTTPException(429,{"code":"question_quota_exceeded"})
    conn.execute("INSERT INTO question_usage(message_id,user_id,day,month) VALUES(?,?,?,?)",(message_id,user_id,day,month))


def _begin(db,settings,actor,course_id,conversation_id,body,source="web"):
    now=int(time.time())
    with db.transaction() as conn:
        actor=student_actor(conn,actor["id"])
        course,_=conversation(conn,actor,course_id,conversation_id)
        conn.execute("UPDATE messages SET status='failed',error='request_expired',updated_at=? WHERE conversation_id=? AND status='pending' AND updated_at<?",
                     (now,conversation_id,now-300))
        previous=conn.execute("SELECT id,question FROM messages WHERE conversation_id=? AND request_id=?",
                              (conversation_id,body.request_id)).fetchone()
        if previous:
            if previous["question"]!=body.question:
                raise HTTPException(409,{"code":"request_id_conflict"})
            return previous["id"],False
        if conn.execute("SELECT 1 FROM messages WHERE conversation_id=? AND status='pending' LIMIT 1",(conversation_id,)).fetchone():
            raise HTTPException(409,{"code":"conversation_busy"})
        identifier=conn.execute(
            "INSERT INTO messages(conversation_id,request_id,source,question,status,revision,created_at,updated_at) VALUES(?,?,?,?,'pending',?,?,?)",
            (conversation_id,body.request_id,source,body.question,course["revision"],now,now),
        ).lastrowid
        _reserve_quota(conn,settings,actor["id"],identifier)
    return identifier,True


def _history(conn,message):
    rows=conn.execute(
        "SELECT question,answer,status,citation_ids FROM messages WHERE conversation_id=? AND id<? AND revision=? "
        "AND status IN ('answered','partial','refused') ORDER BY id DESC LIMIT 4",
        (message["conversation_id"],message["id"],message["revision"]),
    ).fetchall()
    return [{"question":row["question"],"answer":row["answer"][:1200],"status":_answer_status(row)}
            for row in reversed(rows)]


def _answer_status(row):
    return "general" if row["status"]=="partial" and row["citation_ids"]=="[]" else row["status"]


def _cache_rows(conn,ai,course_id,revision):
    return conn.execute(
        "SELECT * FROM faq_cache WHERE course_id=? AND revision=? AND embedding_model=? AND llm_model=? ORDER BY created_at DESC LIMIT 500",
        (course_id,revision,ai.settings.embedding_model,ai.settings.llm_model),
    ).fetchall()


def _cache_hit(rows,question,vector=None):
    for row in rows:
        if row["question"]==question:
            return row
    if vector is None:
        return None
    wanted=signature(question)
    best=None
    score=.95
    for row in rows:
        if row["dimension"]!=len(vector) or signature(row["question"])!=wanted or len(row["vector"])!=len(vector)*4:
            continue
        similarity=float(np.frombuffer(row["vector"],dtype="<f4")@vector)
        if similarity>=score:
            best,score=row,similarity
    return best


def _public(message,revision,evidence):
    if message["revision"]!=revision:
        return {"id":message["id"],"question":message["question"],"status":"stale","answer":None,"citations":[],"error":"course_content_changed","attempt":message["attempt"]}
    if message["status"]=="pending" and int(time.time())-message["updated_at"]>300:
        return {"id":message["id"],"question":message["question"],"status":"failed","answer":None,"citations":[],"error":"request_expired","attempt":message["attempt"]}
    identifiers=json.loads(message["citation_ids"])
    status=_answer_status(message)
    answer=message["answer"]
    if status=="general":
        answer=f"{GENERAL_NOTICE}\n\n{answer}"
    return {"id":message["id"],"question":message["question"],"status":status,"answer":answer,
            "citations":[evidence[i] for i in identifiers if i in evidence],"error":message["error"],"attempt":message["attempt"]}


def message_result(db,actor,course_id,conversation_id,identifier):
    with db.snapshot() as conn:
        actor=student_actor(conn,actor["id"])
        course,_=conversation(conn,actor,course_id,conversation_id)
        row=conn.execute("SELECT * FROM messages WHERE id=? AND conversation_id=?",(identifier,conversation_id)).fetchone()
        if not row:
            raise HTTPException(404,{"code":"message_not_found"})
        evidence=citation_map(conn,course_id,json.loads(row["citation_ids"])) if row["revision"]==course["revision"] else {}
        return _public(row,course["revision"],evidence)


def _finalize(db,actor,course_id,message,ai,status,answer,ids,error,cache,cache_hit=None):
    denied=False
    now=int(time.time())
    with db.transaction() as conn:
        current=conn.execute("SELECT * FROM messages WHERE id=?",(message["id"],)).fetchone()
        if not current or current["attempt"]!=message["attempt"] or current["status"]!="pending":
            return
        try:
            actor=student_actor(conn,actor["id"])
            course,_=conversation(conn,actor,course_id,message["conversation_id"])
        except HTTPException:
            denied=True
            status,answer,ids,error="failed",None,[],"course_access_changed"
        else:
            if course["revision"]!=message["revision"]:
                status,answer,ids,error="failed",None,[],"course_content_changed"
            elif ids and len(citation_map(conn,course_id,ids))!=len(ids):
                status,answer,ids,error="failed",None,[],"citation_source_changed"
        conn.execute("UPDATE messages SET status=?,answer=?,citation_ids=?,error=?,updated_at=? WHERE id=?",
                     (status,answer,json.dumps(ids),error,now,message["id"]))
        if not denied and status=="answered" and cache_hit is not None:
            conn.execute("UPDATE faq_cache SET hit_count=hit_count+1 WHERE course_id=? AND revision=? AND question=? AND embedding_model=? AND llm_model=?",
                         (course_id,message["revision"],cache_hit,ai.settings.embedding_model,ai.settings.llm_model))
        if not denied and status=="answered" and cache is not None:
            question,vector=cache
            conn.execute(
                "INSERT INTO faq_cache(course_id,revision,question,vector,dimension,embedding_model,llm_model,answer,citation_ids,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                (course_id,message["revision"],question,vector.astype("<f4").tobytes(),len(vector),
                 ai.settings.embedding_model,ai.settings.llm_model,answer,json.dumps(ids),now),
            )
            conn.execute("DELETE FROM faq_cache WHERE course_id=? AND rowid NOT IN (SELECT rowid FROM faq_cache WHERE course_id=? ORDER BY created_at DESC LIMIT 500)",
                         (course_id,course_id))
    if denied:
        raise HTTPException(404,{"code":"course_not_found"})


def run_message(db,ai,actor,course_id,conversation_id,identifier,on_preview=None):
    with db.snapshot() as conn:
        actor=student_actor(conn,actor["id"])
        course,_=conversation(conn,actor,course_id,conversation_id)
        message=conn.execute("SELECT * FROM messages WHERE id=? AND conversation_id=?",(identifier,conversation_id)).fetchone()
        if not message:
            raise HTTPException(404,{"code":"message_not_found"})
        message=dict(message)
        if message["status"]!="pending":
            return message_result(db,actor,course_id,conversation_id,identifier)
        history=_history(conn,message)
        rows=_cache_rows(conn,ai,course_id,message["revision"]) if not history else []
        available=has_evidence(conn,course_id)
    status,answer,ids,error,cache="refused",REFUSAL,[],None,None
    hit=None
    try:
        evidence=[]
        if available:
            question=normalize(message["question"])
            hit=_cache_hit(rows,question)
            if hit:
                status,answer,ids="answered",hit["answer"],json.loads(hit["citation_ids"])
            else:
                query=search_query(message["question"],history)
                vector=ai.embed([query])[0]
                hit=_cache_hit(rows,question,vector)
                if hit:
                    status,answer,ids="answered",hit["answer"],json.loads(hit["citation_ids"])
                else:
                    with db.snapshot() as conn:
                        actor=student_actor(conn,actor["id"])
                        current,_=conversation(conn,actor,course_id,conversation_id)
                        if current["revision"]!=message["revision"]:
                            raise ProviderError("course_content_changed")
                        evidence=retrieve(conn,course_id,query,vector,ai.settings.embedding_model)
        if status=="refused" and (evidence or ai.configured["llm"]):
            payload={"course":course["name"],"question":message["question"],"history":history,"evidence":evidence}
            if on_preview is None:
                output=ai.structured(SYSTEM,payload,"course_answer",ANSWER_SCHEMA)
            else:
                output=ai.structured_stream(SYSTEM,payload,"course_answer",ANSWER_SCHEMA,
                                            lambda raw: on_preview(answer_preview(raw)))
            status,answer,ids=validate_answer(output,evidence)
            if status=="answered" and not history:
                cache=(question,vector)
    except ProviderError as exc:
        status,answer,ids,error,cache="failed",None,[],exc.code,None
    except HTTPException:
        status,answer,ids,error,cache="failed",None,[],"course_access_changed",None
    except Exception as exc:
        logger.error("RAG processing failed: %s",type(exc).__name__)
        status,answer,ids,error,cache="failed",None,[],"internal_error",None
    _finalize(db,actor,course_id,message,ai,status,answer,ids,error,cache,hit["question"] if hit else None)
    return message_result(db,actor,course_id,conversation_id,identifier)


def ask_question(db,settings,ai,actor,course_id,conversation_id,body,source="web"):
    identifier,created=_begin(db,settings,actor,course_id,conversation_id,body,source)
    return run_message(db,ai,actor,course_id,conversation_id,identifier) if created else message_result(db,actor,course_id,conversation_id,identifier)


@router.post("/conversations",status_code=201)
def new_conversation(course_id: int,request: Request,user=Depends(require_role("student"))):
    return {"id":create_conversation(request.app.state.db,user,course_id)}


def history_window(after: int, before: int | None) -> tuple[str, tuple[int, ...]]:
    # Keep the existing ascending API for older clients. before=0 starts at
    # the newest record, and positive cursors page backwards by indexed IDs.
    if before is None:
        return "AND id > ? ORDER BY id", (after,)
    if after:
        raise HTTPException(422, {"code": "invalid_history_cursor"})
    if before == 0:
        return "ORDER BY id DESC", ()
    return "AND id < ? ORDER BY id DESC", (before,)


@router.get("/conversations")
def list_conversations(
    course_id: int, request: Request, user=Depends(require_role("student")),
    after: int=Query(0, ge=0), limit: int=Query(30, ge=1, le=100),
    before: int | None=Query(None, ge=0),
):
    window, params = history_window(after, before)
    with request.app.state.db.connect() as conn:
        require_course(conn, user, course_id)
        rows = conn.execute(
            f"SELECT id,created_at FROM conversations WHERE course_id=? AND user_id=? {window} LIMIT ?",
            (course_id, user["id"], *params, limit + 1),
        ).fetchall()
    return {"items":[dict(row) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    course_id: int, conversation_id: int, request: Request, user=Depends(require_role("student")),
    after: int=Query(0, ge=0), limit: int=Query(30, ge=1, le=50),
    before: int | None=Query(None, ge=0),
):
    window, params = history_window(after, before)
    with request.app.state.db.snapshot() as conn:
        course,_=conversation(conn,user,course_id,conversation_id)
        rows = conn.execute(
            f"SELECT * FROM messages WHERE conversation_id=? {window} LIMIT ?",
            (conversation_id, *params, limit + 1),
        ).fetchall()
        identifiers=[identifier for row in rows[:limit] if row["revision"]==course["revision"] for identifier in json.loads(row["citation_ids"])]
        evidence=citation_map(conn,course_id,identifiers)
    return {"items":[_public(row,course["revision"],evidence) for row in rows[:limit]],"next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}


@router.get("/conversations/{conversation_id}/messages/{identifier}")
def get_message(course_id: int, conversation_id: int, identifier: int, request: Request,
                user=Depends(require_role("student"))):
    return message_result(request.app.state.db, user, course_id, conversation_id, identifier)


@router.post("/conversations/{conversation_id}/messages")
def ask(course_id: int,conversation_id: int,body: Question,request: Request,user=Depends(require_role("student"))):
    state=request.app.state
    return ask_question(state.db,state.settings,state.ai,user,course_id,conversation_id,body)


def _event(kind, **payload):
    return json.dumps({"type":kind,**payload},ensure_ascii=False,separators=(",",":"))+"\n"


@router.post("/conversations/{conversation_id}/messages/stream")
def stream_message(course_id: int, conversation_id: int, body: Question, request: Request,
                   user=Depends(require_role("student")),
                   authorization: HTTPAuthorizationCredentials=Depends(bearer)):
    state=request.app.state
    identifier,created=_begin(state.db,state.settings,user,course_id,conversation_id,body)

    def current_result():
        actor=get_user(request,authorization)
        return message_result(state.db,actor,course_id,conversation_id,identifier)

    async def events():
        try:
            if not created:
                yield _event("final",message=await asyncio.to_thread(current_result))
                return
            loop=asyncio.get_running_loop()
            latest=""
            sent=""

            def update(value):
                nonlocal latest
                latest=value

            def preview(value):
                loop.call_soon_threadsafe(update,value)

            task=asyncio.create_task(asyncio.to_thread(
                run_message,state.db,state.ai,user,course_id,conversation_id,identifier,preview))
            state.answer_tasks.add(task)

            def finished(done):
                state.answer_tasks.discard(done)
                if not done.cancelled():
                    done.exception()

            task.add_done_callback(finished)
            yield _event("progress",id=identifier)
            heartbeat=time.monotonic()
            while not task.done():
                if latest!=sent:
                    message=await asyncio.to_thread(current_result)
                    if message["status"]!="pending":
                        yield _event("final",message=message)
                        return
                    sent=latest
                    yield _event("preview",answer=sent)
                    heartbeat=time.monotonic()
                elif time.monotonic()-heartbeat>=10:
                    message=await asyncio.to_thread(current_result)
                    if message["status"]!="pending":
                        yield _event("final",message=message)
                        return
                    yield _event("heartbeat")
                    heartbeat=time.monotonic()
                await asyncio.sleep(.05)
            await task
            # Revalidate the current session, course and revision before sending final text.
            yield _event("final",message=await asyncio.to_thread(current_result))
        except HTTPException as error:
            code=error.detail.get("code","request_failed") if isinstance(error.detail,dict) else "request_failed"
            yield _event("error",status=error.status_code,code=code)
        except Exception as error:
            logger.error("Answer stream failed: %s",type(error).__name__)
            yield _event("error",status=500,code="internal_error")

    return StreamingResponse(events(),media_type="application/x-ndjson",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})


@router.post("/conversations/{conversation_id}/messages/{identifier}/retry")
def retry_message(course_id: int,conversation_id: int,identifier: int,request: Request,user=Depends(require_role("student"))):
    state=request.app.state
    now=int(time.time())
    with state.db.transaction() as conn:
        user=student_actor(conn,user["id"])
        course,_=conversation(conn,user,course_id,conversation_id)
        row=conn.execute("SELECT * FROM messages WHERE id=? AND conversation_id=?",(identifier,conversation_id)).fetchone()
        if not row:
            raise HTTPException(404,{"code":"message_not_found"})
        stale_pending=row["status"]=="pending" and now-row["updated_at"]>300
        if (row["status"]!="failed" and not stale_pending) or row["attempt"]>=3:
            raise HTTPException(409,{"code":"message_not_retryable"})
        if conn.execute("SELECT 1 FROM messages WHERE conversation_id=? AND id<>? AND status='pending' AND updated_at>=? LIMIT 1",
                        (conversation_id,identifier,now-300)).fetchone():
            raise HTTPException(409,{"code":"conversation_busy"})
        conn.execute("UPDATE messages SET status='pending',attempt=attempt+1,revision=?,error=NULL,updated_at=? WHERE id=?",
                     (course["revision"],now,identifier))
    return run_message(state.db,state.ai,user,course_id,conversation_id,identifier)


@router.delete("/faq")
def clear_faq(course_id: int,request: Request,user=Depends(require_role(*MANAGERS))):
    with request.app.state.db.transaction() as conn:
        require_course(conn,user,course_id,manage=True)
        count=conn.execute("DELETE FROM faq_cache WHERE course_id=?",(course_id,)).rowcount
        record(conn,user,f"faq_cleared:{course_id}")
    return {"deleted":count}
