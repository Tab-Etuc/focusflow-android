"""Populate a new isolated database for the Android UI smoke test."""
import os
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
    path.unlink()
    print("Synthetic accounts, video and live embeddings ready.")


if __name__=="__main__":
    main()
