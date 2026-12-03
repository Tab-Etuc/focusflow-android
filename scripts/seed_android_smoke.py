"""Populate a new isolated database for the Android UI smoke test."""
import json
import os
import time
import subprocess
from pathlib import Path

import imageio_ffmpeg
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.worker import Transcriber, process_one


def main():
    settings=Settings.from_env()
    if not settings.data_dir.name.startswith("focusflow-ui-") or settings.data_dir.exists():
        raise SystemExit("Refusing to seed a non-new UI test directory")
    phrase=os.environ["FOCUSFLOW_UI_PASSWORD"]
    settings.data_dir.mkdir(parents=True)
    path=settings.data_dir/"lesson.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                    "testsrc2=size=640x360:rate=24:duration=20","-c:v","libx264","-preset","ultrafast","-crf","18","-pix_fmt","yuv420p","-y",str(path)],check=True,timeout=30)
    with TestClient(create_app(settings)) as client:
        def account(role):
            response=client.post("/auth/register",json={"name":"UI "+role,"email":role+"@example.test","password":phrase})
            response.raise_for_status()
            with client.app.state.db.transaction() as conn:
                conn.execute("UPDATE users SET role=? WHERE id=?",(role,response.json()["user"]["id"]))
            return {"Authorization":"Bearer "+response.json()["access_token"]}
        teacher=account("teacher")
        student=account("student")
        account("admin")
        response=client.post("/courses",headers=teacher,json={"name":"Synthetic SQL","status":"published"})
        response.raise_for_status()
        root=f"/courses/{response.json()['id']}"
        client.post(root+"/enrollments",headers=teacher,json={"email":"student@example.test"}).raise_for_status()
        client.put(root+"/offline-policy",headers=teacher,json={"enabled":True}).raise_for_status()
        data=path.read_bytes()
        assert 1024*1024 < len(data) < 8*1024*1024, "Offline fixture must exercise multiple encrypted chunks"
        response=client.post(root+"/uploads",headers=teacher,json={"filename":"lesson.mp4","size":len(data)})
        response.raise_for_status()
        upload=response.json()["id"]
        client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=teacher,content=data).raise_for_status()
        response=client.post(root+"/video-batches",headers=teacher,json={"items":[{"title":"JOIN lesson","upload_id":upload,"authorized":True}]})
        response.raise_for_status()
        video=response.json()["items"][0]["video_id"]
        client.put(root+f"/videos/{video}/captions",headers=teacher,
                   json={"content":"WEBVTT\n\n00:00:02.000 --> 00:00:15.000\nLEFT JOIN 保留左表所有資料列，沒有配對的右表欄位填入 NULL。\n",
                         "duration_ms":20000}).raise_for_status()
        assert process_one(client.app.state.db,settings,client.app.state.ai,Transcriber())
        response=client.get(root+f"/videos/{video}",headers=student)
        response.raise_for_status()
        assert response.json()["status"]=="completed",response.json()
        # Deterministic, source-supported cached quiz for UI grading coverage.
        # Set FOCUSFLOW_UI_LIVE_QUIZ=1 to test provider generation independently.
        if os.getenv("FOCUSFLOW_UI_LIVE_QUIZ") != "1":
            with client.app.state.db.transaction() as conn:
                segment=conn.execute("SELECT id FROM segments WHERE video_id=?",(video,)).fetchone()[0]
                course_id=int(root.split("/")[-1])
                revision=conn.execute("SELECT revision FROM courses WHERE id=?",(course_id,)).fetchone()[0]
                evidence=[segment]
                questions=[
                    {"question":"LEFT JOIN 保留哪一張表的全部資料列？","options":["左表","右表","皆不保留","只有配對列"],"correct_index":0,"explanation":"LEFT JOIN 保留左表所有資料列。","cited_ids":evidence},
                    {"question":"沒有配對時，右表欄位填入什麼？","options":["NULL","0","空字串","任意值"],"correct_index":0,"explanation":"沒有配對的右表欄位填入 NULL。","cited_ids":evidence},
                    {"question":"左表中沒有配對的資料列是否保留？","options":["是","否","只保留右表","教材未提及"],"correct_index":0,"explanation":"左表所有資料列都會保留。","cited_ids":evidence},
                ]
                conn.execute("INSERT INTO quizzes(course_id,video_id,revision,status,content,updated_at) VALUES(?,?,?,'ready',?,?)",
                             (course_id,video,revision,json.dumps({"questions":questions},ensure_ascii=False),int(time.time())))

    path.unlink()
    print("Synthetic accounts, video and live embeddings ready.")


if __name__=="__main__":
    main()
