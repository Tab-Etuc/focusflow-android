"""Create demo accounts and a synthetic lesson in an empty production database."""
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time

from dotenv import dotenv_values
import httpx
import imageio_ffmpeg

from backend.admin import ManagedUser, create_managed_user
from backend.config import Settings
from backend.db import Database


def main():
    root=Path(__file__).resolve().parents[1]
    config=Path.home()/".config/focusflow/server.env"
    values=dotenv_values(config)
    os.environ.update({k:v for k,v in values.items() if v is not None})
    settings=Settings.from_env()
    if settings.data_dir.resolve()!=root/"data/production":
        raise SystemExit("Production directory not configured")
    destination=Path.home()/".config/focusflow/demo-credentials.json"
    db=Database(settings.data_dir)
    with db.connect() as conn:
        if conn.execute("SELECT count(*) FROM users").fetchone()[0] or destination.exists():
            raise SystemExit("Database is not empty; refusing to overwrite")
    accounts={}
    for role in ("admin","teacher","student"):
        phrase=secrets.token_hex(24)
        accounts[role]=ManagedUser(name=f"FocusFlow {role}",email=f"demo-{role}@example.test",
                                   role=role,password=phrase)
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as stream:
        json.dump({role:body.model_dump() for role,body in accounts.items()},stream,ensure_ascii=False,indent=2)
    for body in accounts.values():
        create_managed_user(db,body)
    with httpx.Client(base_url=values["FOCUSFLOW_PUBLIC_BASE_URL"],timeout=30) as client:
        def login(role):
            body=accounts[role].model_dump(include={"email","password","role"})
            result=client.post("/auth/admin/login" if role=="admin" else "/auth/login",json=body)
            result.raise_for_status()
            return {"Authorization":"Bearer "+result.json()["access_token"]}
        teacher=login("teacher")
        student=login("student")
        login("admin")
        res=client.post("/courses",headers=teacher,json={"name":"資料庫系統｜SQL JOIN 示範","description":"自製合成教材，供課堂驗收。","status":"published"})
        res.raise_for_status()
        path=f"/courses/{res.json()['id']}"
        client.post(path+"/enrollments",headers=teacher,json={"email":accounts["student"].email}).raise_for_status()
        with TemporaryDirectory(prefix="focusflow-demo-") as tmp:
            movie=Path(tmp)/"lesson.mp4"
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi",
                            "-i","color=c=teal:s=320x180:d=20","-c:v","libx264","-pix_fmt","yuv420p","-y",str(movie)],check=True,timeout=30)
            data=movie.read_bytes()
        res=client.post(path+"/uploads",headers=teacher,json={"filename":"lesson.mp4","size":len(data)})
        res.raise_for_status()
        upload=res.json()["id"]
        client.put(path+f"/uploads/{upload}/chunks?offset=0",headers=teacher,content=data).raise_for_status()
        res=client.post(path+"/video-batches",headers=teacher,json={"items":[{"title":"LEFT JOIN 範例","upload_id":upload,"authorized":True}]})
        res.raise_for_status()
        video=res.json()["items"][0]["video_id"]
        video_path=path+f"/videos/{video}"
        for _ in range(60):
            res=client.put(video_path+"/captions",headers=teacher,json={
                "content":"WEBVTT\n\n00:00:00.000 --> 00:00:19.000\nLEFT JOIN 保留左表所有資料列，沒有配對的右表欄位填入 NULL。\n",
                "duration_ms":20000})
            if res.status_code==200:
                break
            if res.status_code!=409:
                res.raise_for_status()
            time.sleep(1)
        else:
            raise RuntimeError("Could not attach captions")
        for _ in range(60):
            status=client.get(video_path,headers=teacher).json()["status"]
            if status=="completed":
                break
            if status=="failed":
                raise RuntimeError("Video indexing failed")
            time.sleep(1)
        else:
            raise RuntimeError("Worker timeout")
        conv=client.post(path+"/conversations",headers=student).json()["id"]
        res=client.post(path+f"/conversations/{conv}/messages",headers=student,json={"question":"LEFT JOIN 保留哪張表？"})
        res.raise_for_status()
        assert res.json()["status"]=="answered" and res.json()["citations"]
        assert client.get(video_path+"/media",headers={**student,"Range":"bytes=0-31"}).status_code==206
        print("Live HTTPS login, teacher course, enrolled student, worker, RAG and media verified.")
        print("Demo credentials stored locally:",destination)


if __name__=="__main__":
    main()
