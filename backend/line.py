import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass,field
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool

from backend.ai import ProviderError
from backend.config import external_env
from backend.courses import require_course
from backend.qa import Question,ask_question,student_actor
from backend.public import public_base
from backend.session import require_role

router=APIRouter(tags=["LINE"])


@dataclass(frozen=True)
class LineClient:
    signing_key: str=field(repr=False)
    credential: str=field(repr=False)
    bot_id: str=""
    bound_menu_id: str=""

    @classmethod
    def from_env(cls):
        env = external_env()
        return cls(env.get("LINE_CHANNEL_SECRET") or "",env.get("LINE_CHANNEL_ACCESS_TOKEN") or "",env.get("LINE_BOT_ID") or "",env.get("LINE_BOUND_RICH_MENU_ID") or "")

    @property
    def configured(self):
        return bool(self.signing_key and self.credential)

    def verify(self,body,signature):
        expected=base64.b64encode(hmac.new(self.signing_key.encode(),body,hashlib.sha256).digest()).decode()
        return bool(self.signing_key) and hmac.compare_digest(expected.encode("ascii"),signature.encode("utf-8"))

    def set_rich_menu(self,line_id,bound):
        if not self.configured or not self.bound_menu_id:
            raise ProviderError("line_rich_menu_not_configured")
        url="https://api.line.me/v2/bot/user/"+quote(line_id,safe="")+"/richmenu"
        try:
            with httpx.Client(timeout=10,follow_redirects=False) as client:
                response=client.request("POST" if bound else "DELETE",url+("/"+quote(self.bound_menu_id,safe="") if bound else ""),headers={"Authorization":"Bearer "+self.credential})
                if not bound and response.status_code==404:
                    return
                response.raise_for_status()
        except httpx.HTTPError:
            raise ProviderError("line_rich_menu_failed") from None

    def reply(self,reply_id,messages):
        try:
            response=httpx.post("https://api.line.me/v2/bot/message/reply",
                                headers={"Authorization":"Bearer "+self.credential},
                                json={"replyToken":reply_id,"messages":messages},timeout=15)
            response.raise_for_status()
        except httpx.HTTPError:
            raise ProviderError("line_reply_failed") from None


class BindCode(BaseModel):
    course_id: int|None=None


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def text_message(text,quick=None):
    message={"type":"text","text":text[:4900]}
    if quick:
        message["quickReply"]={"items":[{"type":"action","action":{"type":"message","label":name[:20],"text":f"課程 {identifier}"}} for identifier,name in quick]}
    return [message]


@router.post("/line/bind-code")
def binding_code(body: BindCode,request: Request,user=Depends(require_role("student"))):
    if not request.app.state.line.configured:
        raise HTTPException(503,{"code":"line_not_configured"})
    code=secrets.token_urlsafe(12)
    expires=int(time.time())+600
    with request.app.state.db.transaction() as conn:
        user=student_actor(conn,user["id"])
        if conn.execute("SELECT 1 FROM demo_student WHERE user_id=?",(user["id"],)).fetchone():
            raise HTTPException(403,{"code":"demo_line_binding_disabled"})
        if body.course_id is not None:
            require_course(conn,user,body.course_id)
        conn.execute("DELETE FROM line_login_states WHERE user_id=?",(user["id"],))
        conn.execute("INSERT INTO line_bind_codes(user_id,digest,course_id,expires) VALUES(?,?,?,?) "
                     "ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,course_id=excluded.course_id,expires=excluded.expires",
                     (user["id"],digest(code),body.course_id,expires))
    message="綁定 "+code
    bot=request.app.state.line.bot_id
    url=f"https://line.me/R/oaMessage/{quote(bot,safe='')}/?{quote(message,safe='')}" if bot else None
    return {"code":code,"message":message,"expires_at":expires,"url":url}


@router.get("/line/binding")
def binding(request: Request,user=Depends(require_role("student"))):
    with request.app.state.db.connect() as conn:
        row=conn.execute("SELECT course_id,linked_at FROM line_bindings WHERE user_id=?",(user["id"],)).fetchone()
        demo=bool(conn.execute("SELECT 1 FROM demo_student WHERE user_id=?",(user["id"],)).fetchone())
    return {"linked":bool(row),"course_id":row["course_id"] if row else None,
            "configured":request.app.state.line.configured,"demo":demo,"login_configured":request.app.state.line_login.configured,
            "rich_menu_configured":bool(request.app.state.line.configured and getattr(request.app.state.line,"bound_menu_id",""))}


@router.delete("/line/binding",status_code=204)
def unbind(request: Request,user=Depends(require_role("student"))):
    with request.app.state.db.transaction() as conn:
        conn.execute("DELETE FROM line_bindings WHERE user_id=?",(user["id"],))
        conn.execute("DELETE FROM line_bind_codes WHERE user_id=?",(user["id"],))
        conn.execute("DELETE FROM line_login_states WHERE user_id=?",(user["id"],))
    return Response(status_code=204)


def _select_course(conn,actor,course_id):
    require_course(conn,actor,course_id)
    if not conn.execute("SELECT 1 FROM course_videos WHERE course_id=? LIMIT 1",(course_id,)).fetchone():
        return None
    return conn.execute("INSERT INTO conversations(course_id,user_id,created_at) VALUES(?,?,?)",
                        (course_id,actor["id"],int(time.time()))).lastrowid


def _bind(db,line_id,code):
    now=int(time.time())
    with db.transaction() as conn:
        row=conn.execute("SELECT * FROM line_bind_codes WHERE digest=? AND expires>?",(digest(code),now)).fetchone()
        if not row:
            return text_message("綁定碼無效或已過期，請在 App 重新產生。")
        actor=student_actor(conn,row["user_id"])
        if conn.execute("SELECT 1 FROM demo_student WHERE user_id=?",(actor["id"],)).fetchone():
            conn.execute("DELETE FROM line_bind_codes WHERE user_id=?",(actor["id"],))
            return text_message("請使用自己的學生帳號綁定 LINE。")
        course_id=row["course_id"]
        conversation_id=None
        if course_id is not None:
            try:
                conversation_id=_select_course(conn,actor,course_id)
            except HTTPException:
                conversation_id=None
        conn.execute("DELETE FROM line_bind_codes WHERE user_id=?",(actor["id"],))
        conn.execute("DELETE FROM line_login_states WHERE user_id=?",(actor["id"],))
        conn.execute("DELETE FROM line_bindings WHERE line_id=? OR user_id=?",(line_id,actor["id"]))
        conn.execute("INSERT INTO line_bindings(line_id,user_id,course_id,conversation_id,linked_at) VALUES(?,?,?,?,?)",
                     (line_id,actor["id"],course_id if conversation_id else None,conversation_id,now))
    return text_message("綁定完成！可以直接提問。" if conversation_id else "綁定完成！請輸入「切換課程」。")


def handle_text(state,line_id,text,event_id):
    text=text.strip()
    if text.startswith("綁定 "):
        return _bind(state.db,line_id,text[3:].strip())
    with state.db.transaction() as conn:
        linked=conn.execute("SELECT * FROM line_bindings WHERE line_id=?",(line_id,)).fetchone()
        if not linked:
            return text_message("請先在 FocusFlow App 產生綁定碼。")
        actor=student_actor(conn,linked["user_id"])
        if text=="切換課程":
            courses=conn.execute("SELECT c.id,c.name FROM courses c JOIN enrollments e ON e.course_id=c.id "
                                 "WHERE e.user_id=? AND e.active=1 AND c.status='published' ORDER BY c.id LIMIT 4",(actor["id"],)).fetchall()
            conn.execute("UPDATE line_bindings SET selecting=1,course_id=NULL,conversation_id=NULL WHERE line_id=?",(line_id,))
            if not courses:
                return text_message("目前沒有可選課程。")
            return text_message("請選擇課程：",[(row["id"],row["name"]) for row in courses])
        if linked["selecting"] and text.startswith("課程 "):
            try:
                course_id=int(text[3:].strip())
                conversation_id=_select_course(conn,actor,course_id)
            except (ValueError,HTTPException):
                return text_message("沒有此課程的存取權限，請重新選擇。")
            if not conversation_id:
                return text_message("此課程目前尚無影片，暫時無法提問。")
            conn.execute("UPDATE line_bindings SET course_id=?,conversation_id=?,selecting=0 WHERE line_id=?",
                         (course_id,conversation_id,line_id))
            return text_message("已選定課程，可以開始提問。")
        if linked["selecting"] or not linked["course_id"] or not linked["conversation_id"]:
            return text_message("請先輸入「切換課程」並選擇課程。")
        course_id,conversation_id=linked["course_id"],linked["conversation_id"]
        try:
            require_course(conn,actor,course_id)
        except HTTPException:
            conn.execute("UPDATE line_bindings SET course_id=NULL,conversation_id=NULL,selecting=0 WHERE line_id=?",(line_id,))
            return text_message("課程權限已變更，請重新選擇課程。")
    try:
        question=Question(question=text,request_id="line-"+event_id)
        result=ask_question(state.db,state.settings,state.ai,actor,course_id,conversation_id,question,source="line")
    except ValidationError:
        return text_message("問題請填寫 1 至 50 個字。")
    except HTTPException as error:
        if error.status_code==429:
            return text_message("今日或本月提問額度已達上限。")
        return text_message("目前無法提問，請確認課程權限或稍後再試。")
    if result["status"] not in ("answered","partial","refused","general"):
        return text_message("助教暫時無法回答，請稍後再試。")
    lines=[result["answer"]]
    if result["citations"]:
        ids=list(dict.fromkeys(item["video_id"] for item in result["citations"]))
        marks=",".join("?" for _ in ids)
        with state.db.snapshot() as conn:
            require_course(conn,actor,course_id)
            youtube={row["id"]:row["youtube_id"] for row in conn.execute(
                f"SELECT v.id,v.youtube_id FROM videos v JOIN course_videos cv ON cv.video_id=v.id WHERE cv.course_id=? AND v.id IN ({marks})",
                (course_id,*ids))}
        lines.append("\n來源：")
        for citation in result["citations"][:5]:
            seconds=citation["start_ms"]//1000
            label=f"{citation['title']} {seconds//60:02d}:{seconds%60:02d}"
            identifier=youtube.get(citation["video_id"])
            try:
                base=public_base()
            except HTTPException:
                base=None
            if base:
                # Open the authenticated FocusFlow lesson rather than exposing a private media grant.
                link=f"{base}/app/?course={course_id}&video={citation['video_id']}&t={seconds}"
            elif identifier:
                link=f"https://youtu.be/{identifier}?t={seconds}"
            else:
                link=None
            lines.append(label+(f" {link}" if link else "（請回 App 查看）"))
    return text_message("\n".join(lines))


def _event(state,event):
    source=event.get("source") or {}
    message=event.get("message") or {}
    if not isinstance(source,dict) or not isinstance(message,dict):
        return True
    if event.get("type")!="message" or source.get("type")!="user" or message.get("type")!="text":
        return True
    event_id,line_id,reply_id,text=event.get("webhookEventId"),source.get("userId"),event.get("replyToken"),message.get("text")
    if not all(isinstance(value,str) and value for value in (event_id,line_id,reply_id,text)):
        return True
    if len(event_id)>100 or len(line_id)>128 or len(reply_id)>128 or len(text)>5000:
        return True
    now=int(time.time())
    messages=None
    with state.db.transaction() as conn:
        conn.execute("DELETE FROM line_events WHERE updated_at<?",(now-7*86400,))
        row=conn.execute("SELECT * FROM line_events WHERE event_id=?",(event_id,)).fetchone()
        if row:
            if row["state"]=="done" or (row["state"]=="processing" and row["updated_at"]>now-300):
                return True
            if row["state"]=="ready":
                messages=json.loads(row["result"])
            else:
                conn.execute("UPDATE line_events SET updated_at=? WHERE event_id=?",(now,event_id))
        else:
            conn.execute("INSERT INTO line_events(event_id,state,updated_at) VALUES(?,'processing',?)",(event_id,now))
    if messages is None:
        ordinary=not text.startswith(("綁定 ","課程 ")) and text.strip()!="切換課程"
        def current_scope():
            with state.db.snapshot() as conn:
                row=conn.execute("SELECT b.user_id,b.course_id,b.conversation_id,c.revision FROM line_bindings b LEFT JOIN courses c ON c.id=b.course_id WHERE b.line_id=?",
                                 (line_id,)).fetchone()
                return tuple(row) if row else None
        before=current_scope() if ordinary else None
        try:
            messages=handle_text(state,line_id,text,event_id)
        except HTTPException:
            messages=text_message("目前無法操作，請重新綁定或選擇課程。")
        if ordinary and before!=current_scope():
            messages=text_message("課程權限或內容已變更，請重新選擇課程。")
        # A redelivery after a failed external reply must never replay stale course content.
        retry_notice=text_message("先前回覆傳送失敗，請重新提問。")
        with state.db.transaction() as conn:
            conn.execute("UPDATE line_events SET state='ready',result=?,updated_at=? WHERE event_id=?",
                         (json.dumps(retry_notice,ensure_ascii=False),int(time.time()),event_id))
    try:
        state.line.reply(reply_id,messages)
    except ProviderError:
        return False
    with state.db.transaction() as conn:
        conn.execute("UPDATE line_events SET state='done',result=NULL,updated_at=? WHERE event_id=?",(int(time.time()),event_id))
    return True


@router.post("/line/webhook")
async def webhook(request: Request,signature: str=Header(default="",alias="X-Line-Signature")):
    state=request.app.state
    if not state.line.configured:
        raise HTTPException(503,{"code":"line_not_configured"})
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>1024**2:
            raise HTTPException(413,{"code":"webhook_too_large"})
        raw.extend(chunk)
    if not state.line.verify(bytes(raw),signature):
        raise HTTPException(401,{"code":"invalid_line_signature"})
    try:
        events=json.loads(raw)["events"]
        if not isinstance(events,list) or len(events)>100 or any(not isinstance(e,dict) for e in events):
            raise ValueError
    except (TypeError,ValueError,KeyError):
        raise HTTPException(400,{"code":"invalid_line_event"}) from None
    ok=True
    for event in events:
        ok=await run_in_threadpool(_event,state,event) and ok
    if not ok:
        raise HTTPException(503,{"code":"line_reply_failed"})
    return {"ok":True}


def process_rich_menus(db,line):
    """Apply one queued binding/menu change; a generation protects newer bindings."""
    if not line.configured or not line.bound_menu_id:
        return False
    now=int(time.time())
    with db.transaction() as conn:
        job=conn.execute("SELECT * FROM line_menu_jobs WHERE next_attempt<=? ORDER BY next_attempt,line_id LIMIT 1",(now,)).fetchone()
        if not job:
            return False
        bound=bool(conn.execute("SELECT 1 FROM line_bindings WHERE line_id=?",(job["line_id"],)).fetchone())
        conn.execute("UPDATE line_menu_jobs SET next_attempt=? WHERE line_id=? AND generation=?",(now+120,job["line_id"],job["generation"]))
    try:
        line.set_rich_menu(job["line_id"],bound)
    except ProviderError:
        return True
    with db.transaction() as conn:
        conn.execute("DELETE FROM line_menu_jobs WHERE line_id=? AND generation=?",(job["line_id"],job["generation"]))
        desired=bool(conn.execute("SELECT 1 FROM line_bindings WHERE line_id=?",(job["line_id"],)).fetchone())
        if desired!=bound:
            conn.execute("""INSERT INTO line_menu_jobs(line_id) VALUES(?) ON CONFLICT(line_id)
                DO UPDATE SET generation=generation+1,next_attempt=0""",(job["line_id"],))
    return True
