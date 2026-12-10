"""Create independent classroom demo accounts and real sample content on the configured server."""
import json
import os
from pathlib import Path
import secrets
import time

import av
from dotenv import dotenv_values
import httpx

from backend.auth import _password_hash
from backend.config import Settings
from backend.db import Database


def main():
    root = Path(__file__).resolve().parents[1]
    folder = Path.home() / ".config/focusflow"
    os.environ.update({k:v for k,v in dotenv_values(folder / "server.env").items() if v is not None})
    settings = Settings.from_env()
    if settings.data_dir.resolve() != root / "data/production":
        raise SystemExit("Demo requires the explicitly configured production directory")
    base = os.environ["FOCUSFLOW_PUBLIC_BASE_URL"]
    dest = folder / "shared-demo-credentials.json"
    db = Database(settings.data_dir)
    if not dest.exists():
        accounts = {}
        suffix = secrets.token_hex(4)
        for role in ("teacher", "student"):
            accounts[role] = {"name": "FocusFlow 示範教師" if role=="teacher" else "FocusFlow 示範學生",
                              "email": f"shared-{role}-{suffix}@example.test", "password": secrets.token_hex(12), "role": role}
        fd = os.open(dest, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(accounts, stream, ensure_ascii=False, indent=2)
    else:
        accounts = json.loads(dest.read_text())
    # Only these newly generated demo identities are created; existing users are untouched.
    with db.transaction() as conn:
        for account in accounts.values():
            row = conn.execute("SELECT role FROM users WHERE email=?", (account["email"],)).fetchone()
            if row and row["role"]!=account["role"]:
                raise RuntimeError("Demo account role changed")
            if not row:
                conn.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                             (account["name"],account["email"],_password_hash(account["password"]),account["role"],int(time.time())))
    with httpx.Client(base_url=base,timeout=120) as client:
        def login(role):
            body = accounts[role]
            response = client.post("/auth/login",json={k:body[k] for k in ("email","password","role")})
            response.raise_for_status()
            return {"Authorization":"Bearer "+response.json()["access_token"]}
        teacher, student = login("teacher"), login("student")
        course_name = "資料庫系統｜SQL JOIN 實作"
        courses = client.get("/courses",headers=teacher).json()["items"]
        course = next((c for c in courses if c["name"]==course_name),None)
        if not course:
            response = client.post("/courses",headers=teacher,json={"name":course_name,"description":"自製 SQL 教學教材、AI 問答、測驗及自動短影音示範","status":"published"})
            response.raise_for_status()
            course = response.json()
        path = f"/courses/{course['id']}"
        client.post(path+"/enrollments",headers=teacher,json={"email":accounts["student"]["email"]}).raise_for_status()
        client.put(path+"/offline-policy",headers=teacher,json={"enabled":True}).raise_for_status()
        title = "LEFT JOIN｜保留左表的所有資料"
        videos = client.get(path+"/videos",headers=teacher).json()["items"]
        video = next((v for v in videos if v["title"]==title),None)
        if not video:
            source = root/"data/releases/focusflow-tutorial.mp4"
            data = source.read_bytes()
            with av.open(str(source)) as media:
                duration = int(media.duration/1000)
            response = client.post(path+"/uploads",headers=teacher,json={"filename":"sql-lesson.mp4","size":len(data)})
            response.raise_for_status()
            upload = response.json()["id"]
            for offset in range(0,len(data),response.json()["chunk_size"]):
                client.put(path+f"/uploads/{upload}/chunks?offset={offset}",headers=teacher,content=data[offset:offset+response.json()["chunk_size"]]).raise_for_status()
            response = client.post(path+"/video-batches",headers=teacher,json={"items":[{"title":title,"upload_id":upload,"authorized":True}]})
            response.raise_for_status()
            video = {"id":response.json()["items"][0]["video_id"]}
            caption = ("WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nLEFT JOIN 保留左表所有資料列。\n\n"
                       "00:00:05.000 --> 00:00:12.000\n若右表沒有配對，右表的欄位填入 NULL。\n\n"
                       "00:00:12.000 --> 00:00:20.000\n左表沒有配對的資料仍然保留。\n")
            # A newly queued job can be claimed immediately; wait for its first attempt before replacing captions.
            for _ in range(45):
                response = client.put(path+f"/videos/{video['id']}/captions",headers=teacher,json={"content":caption,"duration_ms":duration})
                if response.status_code==200: break
                if response.status_code!=409: response.raise_for_status()
                time.sleep(2)
            else: raise RuntimeError("Could not install captions")
        video_path = path+f"/videos/{video['id']}"
        for _ in range(90):
            current = client.get(video_path,headers=teacher).json()
            if current["status"]=="completed": break
            if current["status"]=="failed": raise RuntimeError("Demo processing failed: "+str(current.get("error")))
            time.sleep(2)
        else: raise RuntimeError("Demo indexing timed out")
        client.get(video_path+"/transcript",headers=student).raise_for_status()
        media = client.get(video_path+"/media",headers={**student,"Range":"bytes=0-31"})
        assert media.status_code==206
        question = "LEFT JOIN 保留哪張表？"
        topics = client.get(path+"/short-topics",headers=teacher).json()["items"]
        if not topics:
            conv = client.post(path+"/conversations",headers=student).json()["id"]
            answer = client.post(path+f"/conversations/{conv}/messages",headers=student,json={"question":question})
            answer.raise_for_status()
            assert answer.json()["status"] in ("answered","partial") and answer.json()["citations"], "Demo answer verification failed"
            topics = client.get(path+"/short-topics",headers=teacher).json()["items"]
        if not topics:
            raise RuntimeError("No source-backed short topic")
        topic = topics[0]["topic"]
        scripts = client.get(path+"/short-scripts",headers=teacher).json()["items"]
        script = next((item for item in scripts if item["topic"]==topic and item["status"] in ("draft","approved")),None)
        if not script:
            response = client.post(path+"/short-scripts",headers=teacher,json={"topic":topic})
            response.raise_for_status()
            script = response.json()
        identifier = script["id"]
        detail_url = path+f"/short-scripts/{identifier}"
        detail = client.get(detail_url,headers=teacher).json()
        if detail["status"]=="draft":
            version = detail["current_version"]
            content = next(v["content"] for v in detail["versions"] if v["version"]==version)
            length = len(content["hook"])+sum(len(s["narration"]) for s in content["scenes"])
            if length>260:
                revised=client.post(detail_url+"/review",headers=teacher,json={"version":version,"action":"revise","feedback":"請縮短為總旁白 150 至 200 字，保留左表與 NULL 兩項教學重點。","mode":"narrative"})
                revised.raise_for_status()
                detail=client.get(detail_url,headers=teacher).json()
            client.post(detail_url+"/review",headers=teacher,json={"version":detail["current_version"],"action":"approve"}).raise_for_status()
            detail=client.get(detail_url,headers=teacher).json()
        job=client.post(detail_url+"/render",headers=teacher,json={"version":detail["current_version"],"ai_disclosed":True,"consent":True})
        job.raise_for_status()
        job_id=job.json()["id"]
        for _ in range(90):
            items=client.get(path+"/short-renders",headers=teacher).json()["items"]
            result=next(item for item in items if item["id"]==job_id)
            if result["status"]=="completed": break
            if result["status"]=="failed": raise RuntimeError("Demo rendering failed: "+str(result["error"]))
            time.sleep(2)
        else: raise RuntimeError("Demo rendering timed out")
        asset_id=result["asset_id"]
        asset=next(item for item in client.get(path+"/short-assets",headers=teacher).json()["items"] if item["id"]==asset_id)
        if asset["status"]=="uploaded":
            client.post(path+f"/short-assets/{asset_id}/review",headers=teacher,json={"version":asset["review_version"],"decision":"approve"}).raise_for_status()
        assert any(item["id"]==asset_id for item in client.get("/shorts",headers=student).json()["items"])
        assert client.get(path+f"/short-assets/{asset_id}/media",headers={**student,"Range":"bytes=0-31"}).status_code==206
        print("Public HTTPS teacher/student login, real media Range, transcript, AI citation, AI short generation and publication verified.")
        print("Private demonstration credentials:",dest)
        print("Demo course:",course_name)


if __name__ == "__main__":
    main()
