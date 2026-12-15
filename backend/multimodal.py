"""Optional genuine video/audio vector search; never treats images as text evidence."""
import base64
import heapq
import os
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import httpx
import numpy as np
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field

from backend.ai import ProviderError
from backend.config import external_env
from backend.courses import MANAGERS,require_course
from backend.session import get_user,require_role
from backend.videos import require_video,storage_path
from backend.video_manage import owner_only

router=APIRouter(prefix="/courses/{course_id}",tags=["multimodal retrieval"])


class MultimodalProvider:
    def __init__(self,key="",model="gemini-embedding-2",dimension=3072,transport=None):
        self.key=key
        self.model=model
        self.dimension=dimension
        self.transport=transport
    @classmethod
    def from_env(cls):
        env=external_env()
        return cls(env.get("GEMINI_MULTIMODAL_API_KEY") or "",env.get("GEMINI_MULTIMODAL_MODEL") or "gemini-embedding-2")
    @property
    def configured(self):
        return bool(self.key and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",self.model))
    def embed(self,*,text=None,data=None,mime_type=None):
        if not self.configured:
            raise ProviderError("multimodal_api_not_configured")
        part={"text":text} if text is not None else {"inlineData":{"mimeType":mime_type,"data":base64.b64encode(data).decode()}}
        try:
            with httpx.Client(timeout=60,follow_redirects=False,transport=self.transport) as client:
                response=client.post("https://generativelanguage.googleapis.com/v1beta/models/"+self.model+":embedContent",
                    headers={"x-goog-api-key":self.key},
                    json={"content":{"parts":[part]},"outputDimensionality":self.dimension})
                response.raise_for_status()
                vector=np.asarray(response.json()["embedding"]["values"],dtype=np.float32)
            if vector.shape!=(self.dimension,) or not np.isfinite(vector).all():
                raise ValueError
            norm=float(np.linalg.norm(vector))
            if not np.isfinite(norm) or norm<=0:
                raise ValueError
            return (vector/norm).astype("<f4")
        except (httpx.HTTPError,KeyError,TypeError,ValueError):
            raise ProviderError("multimodal_provider_failed") from None


class IndexRequest(BaseModel):
    consent:bool


@router.get("/videos/{video_id}/multimodal")
def status(course_id:int,video_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    state=request.app.state
    with state.db.snapshot() as conn:
        require_video(conn,user,course_id,video_id,manage=True)
        row=conn.execute("SELECT status,error,updated_at FROM multimodal_jobs WHERE video_id=?",(video_id,)).fetchone()
        count=conn.execute("SELECT COUNT(*) FROM multimodal_vectors WHERE video_id=?",(video_id,)).fetchone()[0]
    return {"configured":state.multimodal.configured,"status":row["status"] if row else "not_indexed",
            "error":row["error"] if row else None,"vectors":count}


@router.post("/videos/{video_id}/multimodal",status_code=202)
def enqueue(course_id:int,video_id:int,body:IndexRequest,request:Request,user=Depends(require_role(*MANAGERS))):
    state=request.app.state
    if not state.multimodal.configured:
        raise HTTPException(503,{"code":"multimodal_api_not_configured"})
    if not body.consent:
        raise HTTPException(422,{"code":"media_consent_required"})
    now=int(time.time())
    with state.db.transaction() as conn:
        video=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(video,user)
        if video["source_kind"]!="local" or video["status"]!="completed":
            raise HTTPException(409,{"code":"local_completed_video_required"})
        old=conn.execute("SELECT status FROM multimodal_jobs WHERE video_id=?",(video_id,)).fetchone()
        if old and old["status"] in ("pending","running"):
            return {"status":old["status"]}
        conn.execute("""INSERT INTO multimodal_jobs(video_id,course_id,actor_id,revision,status,updated_at)
            VALUES(?,?,?,?,'pending',?) ON CONFLICT(video_id) DO UPDATE SET course_id=excluded.course_id,
            actor_id=excluded.actor_id,revision=excluded.revision,status='pending',claim_token=NULL,error=NULL,updated_at=excluded.updated_at""",
            (video_id,course_id,user["id"],video["attempt"],now))
    return {"status":"pending"}


@router.delete("/videos/{video_id}/multimodal",status_code=204)
def revoke(course_id:int,video_id:int,request:Request,user=Depends(require_role(*MANAGERS))):
    from fastapi.responses import Response
    with request.app.state.db.transaction() as conn:
        video=require_video(conn,user,course_id,video_id,manage=True)
        owner_only(video,user)
        conn.execute("DELETE FROM multimodal_jobs WHERE video_id=?",(video_id,))
        conn.execute("DELETE FROM multimodal_vectors WHERE video_id=?",(video_id,))
    return Response(status_code=204)


def check_claim(conn,job):
    if not conn.execute("SELECT 1 FROM multimodal_jobs WHERE video_id=? AND status='running' AND claim_token=?",
                        (job["video_id"],job["claim_token"])).fetchone():
        raise ProviderError("multimodal_job_cancelled")
    actor=conn.execute("SELECT id,role FROM users WHERE id=? AND active=1",(job["actor_id"],)).fetchone()
    if not actor:
        raise ProviderError("course_changed")
    video=require_video(conn,actor,job["course_id"],job["video_id"],manage=True)
    owner_only(video,actor)
    if video["attempt"]!=job["revision"] or video["source_kind"]!="local" or video["status"]!="completed":
        raise ProviderError("course_changed")
    return video


def extract_media(path,start_ms,end_ms,workdir):
    import imageio_ffmpeg
    tool=imageio_ffmpeg.get_ffmpeg_exe()
    duration=min(15,(end_ms-start_ms)/1000)
    outputs=[]
    for modality,suffix,options,mime in (
        ("video","mp4",["-an","-vf","scale=320:-2,fps=4","-c:v","libx264","-threads","1","-pix_fmt","yuv420p"],"video/mp4"),
        ("audio","wav",["-vn","-ar","16000","-ac","1","-c:a","pcm_s16le"],"audio/wav")):
        output=workdir/("sample."+suffix)
        try:
            subprocess.run([tool,"-nostdin","-v","error","-ss",str(start_ms/1000),"-i",str(path),"-t",str(duration),*options,"-y",str(output)],
                           timeout=45,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if output.is_file() and 0<output.stat().st_size<=6*1024**2:
                outputs.append((modality,mime,output.read_bytes()))
        except (OSError,subprocess.SubprocessError):
            continue
    return outputs


def process_multimodal(db,settings,provider):
    if not provider.configured:
        return False
    now=int(time.time())
    with db.transaction() as conn:
        conn.execute("UPDATE multimodal_jobs SET status='failed',claim_token=NULL,error='index_interrupted',updated_at=? WHERE status='running' AND updated_at<?",(now,now-1800))
        job=conn.execute("""UPDATE multimodal_jobs SET status='running',claim_token=?,updated_at=?
            WHERE video_id=(SELECT video_id FROM multimodal_jobs WHERE status='pending' ORDER BY updated_at,video_id LIMIT 1) RETURNING *""",(uuid.uuid4().hex,now)).fetchone()
    if not job:
        return False
    try:
        with db.snapshot() as conn:
            video=check_claim(conn,job)
            rows=conn.execute("SELECT id,start_ms,end_ms FROM segments WHERE video_id=? ORDER BY start_ms,id",(job["video_id"],)).fetchall()
        # Bounded, evenly spaced sample; user explicitly opts into external processing.
        selected=[rows[i] for i in np.linspace(0,len(rows)-1,min(12,len(rows)),dtype=int)] if rows else []
        vectors=[]
        path=storage_path(settings.data_dir,video["storage_id"])
        with tempfile.TemporaryDirectory(prefix="multimodal-",dir=settings.data_dir) as tmp:
            for row in selected:
                for modality,mime,data in extract_media(path,row["start_ms"],row["end_ms"],Path(tmp)):
                    with db.transaction() as conn:
                        check_claim(conn,job)
                        conn.execute("UPDATE multimodal_jobs SET updated_at=? WHERE video_id=? AND claim_token=?",
                                     (int(time.time()),job["video_id"],job["claim_token"]))
                    vector=provider.embed(data=data,mime_type=mime)
                    vectors.append((job["video_id"],row["id"],modality,row["start_ms"],min(row["end_ms"],row["start_ms"]+15000),provider.model,provider.dimension,vector.tobytes()))
        if not vectors:
            raise ProviderError("no_multimodal_media")
        with db.transaction() as conn:
            check_claim(conn,job)
            conn.execute("DELETE FROM multimodal_vectors WHERE video_id=?",(job["video_id"],))
            conn.executemany("INSERT INTO multimodal_vectors(video_id,segment_id,modality,start_ms,end_ms,model,dimension,vector) VALUES(?,?,?,?,?,?,?,?)",vectors)
            conn.execute("UPDATE multimodal_jobs SET status='completed',claim_token=NULL,updated_at=? WHERE video_id=? AND claim_token=?",(int(time.time()),job["video_id"],job["claim_token"]))
    except Exception as exc:
        error=exc.code if isinstance(exc,ProviderError) else "multimodal_index_failed"
        with db.transaction() as conn:
            conn.execute("UPDATE multimodal_jobs SET status='failed',claim_token=NULL,error=?,updated_at=? WHERE video_id=? AND status='running' AND claim_token=?",
                         (error,int(time.time()),job["video_id"],job["claim_token"]))
    return True


class Search(BaseModel):
    question:str=Field(min_length=1,max_length=100)


@router.get("/multimodal-status")
def course_status(course_id:int,request:Request,user=Depends(get_user)):
    state=request.app.state
    with state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        count=conn.execute("""SELECT COUNT(*) FROM multimodal_vectors mv JOIN course_videos cv ON cv.video_id=mv.video_id JOIN videos v ON v.id=mv.video_id WHERE cv.course_id=? AND v.status='completed' AND mv.model=? AND mv.dimension=?""",(course_id,state.multimodal.model,state.multimodal.dimension)).fetchone()[0]
    return {"configured":state.multimodal.configured,"vectors":count}


@router.post("/multimodal-search")
def search(course_id:int,body:Search,request:Request,user=Depends(get_user)):
    state=request.app.state
    with state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        if not state.multimodal.configured:
            raise HTTPException(503,{"code":"multimodal_api_not_configured"})
        if not conn.execute("SELECT 1 FROM multimodal_vectors mv JOIN course_videos cv ON cv.video_id=mv.video_id WHERE cv.course_id=? LIMIT 1",(course_id,)).fetchone():
            return {"items":[]}
    from datetime import datetime
    from zoneinfo import ZoneInfo
    day=datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d")
    with state.db.transaction() as conn:
        require_course(conn,user,course_id)
        row=conn.execute("SELECT count FROM multimodal_usage WHERE user_id=? AND day=?",(user["id"],day)).fetchone()
        if row and row["count"]>=20:
            raise HTTPException(429,{"code":"multimodal_quota_exceeded"})
        conn.execute("INSERT INTO multimodal_usage(user_id,day,count) VALUES(?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET count=count+1",(user["id"],day))
    try:
        vector=state.multimodal.embed(text=body.question)
    except ProviderError as exc:
        raise HTTPException(503,{"code":exc.code}) from None
    heap=[]
    with state.db.snapshot() as conn:
        require_course(conn,user,course_id)
        rows=conn.execute("""SELECT mv.id,mv.modality,mv.video_id,mv.start_ms,mv.end_ms,mv.vector,v.title,s.text
            FROM multimodal_vectors mv JOIN videos v ON v.id=mv.video_id JOIN segments s ON s.id=mv.segment_id
            JOIN course_videos cv ON cv.video_id=mv.video_id
            WHERE cv.course_id=? AND v.status='completed' AND mv.model=? AND mv.dimension=?""",
            (course_id,state.multimodal.model,len(vector)))
        for row in rows:
            if len(row["vector"])!=len(vector)*4:
                continue
            score=float(np.frombuffer(row["vector"],dtype="<f4")@vector)
            if not np.isfinite(score):
                continue
            item={k:row[k] for k in ("id","modality","video_id","start_ms","end_ms","title","text")}
            entry=(score,row["id"],item)
            if len(heap)<10:
                heapq.heappush(heap,entry)
            else:
                heapq.heappushpop(heap,entry)
    return {"items":[{**item,"score":score} for score,_,item in sorted(heap,reverse=True)]}
