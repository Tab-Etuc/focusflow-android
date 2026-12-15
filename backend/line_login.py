"""Optional LINE Login account linking, bound to the current FocusFlow session."""
import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass,field
from urllib.parse import urlencode,urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel,Field

from backend.config import external_env
from backend.courses import require_course,record
from backend.line import _select_course
from backend.qa import student_actor
from backend.session import bearer,_digest,require_role

router=APIRouter(prefix="/line/login",tags=["LINE Login"])


@dataclass(frozen=True)
class LineLogin:
    channel_id:str=""
    secret:str=field(default="",repr=False)
    redirect_uri:str=""

    @classmethod
    def from_env(cls):
        env=external_env()
        return cls(env.get("LINE_LOGIN_CHANNEL_ID") or "",env.get("LINE_LOGIN_CHANNEL_SECRET") or "",
                   env.get("LINE_LOGIN_REDIRECT_URI") or "")

    @property
    def configured(self):
        try:
            url=urlsplit(self.redirect_uri)
            return bool(self.channel_id and self.secret and url.scheme=="https" and url.hostname and not url.username
                        and not url.password and not url.fragment and url.path=="/app/" and url.query=="line_callback=1")
        except ValueError:
            return False

    def exchange(self,code,verifier,nonce):
        try:
            with httpx.Client(timeout=15,follow_redirects=False) as client:
                token=client.post("https://api.line.me/oauth2/v2.1/token",data={
                    "grant_type":"authorization_code","code":code,"redirect_uri":self.redirect_uri,
                    "client_id":self.channel_id,"client_secret":self.secret,"code_verifier":verifier})
                token.raise_for_status()
                id_token=token.json()["id_token"]
                verified=client.post("https://api.line.me/oauth2/v2.1/verify",data={
                    "id_token":id_token,"client_id":self.channel_id,"nonce":nonce})
                verified.raise_for_status()
                identity=verified.json()
                if identity.get("iss")!="https://access.line.me" or str(identity.get("aud"))!=self.channel_id:
                    raise ValueError
                if not hmac.compare_digest(str(identity.get("nonce","")),nonce) or identity.get("exp",0)<=time.time():
                    raise ValueError
                line_id=identity.get("sub")
                if not isinstance(line_id,str) or not 1<=len(line_id)<=128:
                    raise ValueError
                return line_id
        except (httpx.HTTPError,KeyError,TypeError,ValueError):
            raise HTTPException(502,{"code":"line_login_verification_failed"}) from None


class Start(BaseModel):
    course_id:int|None=None
    replace_existing:bool=False


class Complete(BaseModel):
    state:str=Field(min_length=20,max_length=200)
    code:str=Field(min_length=1,max_length=2048)


def eligible(conn,user):
    actor=student_actor(conn,user["id"])
    if conn.execute("SELECT 1 FROM demo_student WHERE user_id=?",(actor["id"],)).fetchone():
        raise HTTPException(403,{"code":"demo_line_binding_disabled"})
    return actor


@router.get("/status")
def status(request:Request,user=Depends(require_role("student"))):
    return {"configured":request.app.state.line_login.configured}


@router.post("/start")
def start(body:Start,request:Request,user=Depends(require_role("student")),
          auth:HTTPAuthorizationCredentials=Depends(bearer)):
    state=request.app.state
    service=state.line_login
    if not service.configured:
        raise HTTPException(503,{"code":"line_login_not_configured"})
    raw,nonce,verifier=(secrets.token_urlsafe(32) for _ in range(3))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    now=int(time.time())
    with state.db.transaction() as conn:
        actor=eligible(conn,user)
        if body.course_id is not None:
            require_course(conn,actor,body.course_id)
        conn.execute("DELETE FROM line_login_states WHERE expires<=? OR user_id=?",(now,actor["id"]))
        conn.execute("DELETE FROM line_bind_codes WHERE user_id=?",(actor["id"],))
        conn.execute("INSERT INTO line_login_states(state_hash,user_id,session_hash,course_id,nonce,verifier,replace_existing,expires) VALUES(?,?,?,?,?,?,?,?)",
                     (_digest(raw),actor["id"],_digest(auth.credentials),body.course_id,nonce,verifier,int(body.replace_existing),now+600))
    params={"response_type":"code","client_id":service.channel_id,"redirect_uri":service.redirect_uri,
            "state":raw,"scope":"openid","nonce":nonce,"code_challenge":challenge,"code_challenge_method":"S256"}
    return {"url":"https://access.line.me/oauth2/v2.1/authorize?"+urlencode(params),"expires_at":now+600}

@router.post("/complete")
def complete(body:Complete,request:Request,user=Depends(require_role("student")),
             auth:HTTPAuthorizationCredentials=Depends(bearer)):
    state=request.app.state
    if not state.line_login.configured:
        raise HTTPException(503,{"code":"line_login_not_configured"})
    session_hash=_digest(auth.credentials)
    state_hash=_digest(body.state)
    now=int(time.time())
    with state.db.transaction() as conn:
        actor=eligible(conn,user)
        row=conn.execute("""UPDATE line_login_states SET claimed=1
            WHERE state_hash=? AND user_id=? AND session_hash=? AND expires>? AND claimed=0
            RETURNING *""",(state_hash,actor["id"],session_hash,now)).fetchone()
        if not row:
            raise HTTPException(400,{"code":"line_login_state_invalid"})
    try:
        line_id=state.line_login.exchange(body.code,row["verifier"],row["nonce"])
        with state.db.transaction() as conn:
            actor=eligible(conn,user)
            now=int(time.time())
            if not conn.execute("SELECT 1 FROM sessions WHERE token_hash=? AND user_id=? AND expires>?",(session_hash,actor["id"],now)).fetchone():
                raise HTTPException(401,{"code":"session_invalid"})
            # Unbind, a new login flow, or a new bind code cancels an in-flight exchange.
            if not conn.execute("SELECT 1 FROM line_login_states WHERE state_hash=? AND claimed=1 AND expires>?",(state_hash,now)).fetchone():
                raise HTTPException(400,{"code":"line_login_state_invalid"})
            conflict=conn.execute("SELECT 1 FROM line_bindings WHERE (line_id=? AND user_id!=?) OR (user_id=? AND line_id!=?)",
                                  (line_id,actor["id"],actor["id"],line_id)).fetchone()
            if conflict and not row["replace_existing"]:
                raise HTTPException(409,{"code":"line_binding_confirmation_required"})
            conversation_id=None
            if row["course_id"] is not None:
                conversation_id=_select_course(conn,actor,row["course_id"])
            conn.execute("DELETE FROM line_bindings WHERE line_id=? OR user_id=?",(line_id,actor["id"]))
            conn.execute("DELETE FROM line_bind_codes WHERE user_id=?",(actor["id"],))
            conn.execute("INSERT INTO line_bindings(line_id,user_id,course_id,conversation_id,linked_at) VALUES(?,?,?,?,?)",
                         (line_id,actor["id"],row["course_id"] if conversation_id else None,conversation_id,now))
            record(conn,actor,"line_login_bound")
            conn.execute("DELETE FROM line_login_states WHERE state_hash=?",(state_hash,))
        return {"linked":True,"course_id":row["course_id"] if conversation_id else None}
    finally:
        with state.db.transaction() as conn:
            conn.execute("DELETE FROM line_login_states WHERE state_hash=?",(state_hash,))
