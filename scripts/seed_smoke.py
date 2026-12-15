"""Populate an isolated database for live client acceptance tests."""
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
    demo_media=os.getenv("FOCUSFLOW_DEMO_MEDIA")
    if demo_media:
        import shutil
        shutil.copyfile(demo_media,path)
    else:
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                        "testsrc2=size=640x360:rate=24:duration=20","-c:v","libx264","-threads","2","-preset","ultrafast","-crf","18","-pix_fmt","yuv420p","-y",str(path)],check=True,timeout=30)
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
        # Keep unrelated interactive material in independent courses.
        for name in ("演算法實驗", "光合作用"):
            extra = client.post("/courses", headers=teacher, json={"name": name, "status": "published"})
            extra.raise_for_status()
            client.post(f"/courses/{extra.json()['id']}/enrollments", headers=teacher,
                        json={"email": "student@example.test"}).raise_for_status()
        data=path.read_bytes()
        assert 0 < len(data) < 8*1024*1024
        if not demo_media:
            assert len(data)>1024*1024, "Offline fixture must exercise multiple encrypted chunks"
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
        if os.getenv("FOCUSFLOW_NATIVE_SMOKE") == "1":
            # Device-only smoke: a known processed synthetic fixture. No AI claims or credentials.
            with client.app.state.db.transaction() as conn:
                conn.execute("UPDATE videos SET status='completed',attempt=1,duration_ms=20000 WHERE id=?", (video,))
                text = "LEFT JOIN 保留左表所有資料列。"
                conn.execute("INSERT INTO segments(video_id,start_ms,end_ms,text,terms,vector,model,dimension) VALUES(?,?,?,?,?,?,?,?)",
                             (video,2000,15000,text,"LEFT JOIN",bytes((0,0,128,63)),"fixture",1))
        else:
            assert process_one(client.app.state.db,settings,client.app.state.ai,Transcriber())
        response=client.get(root+f"/videos/{video}",headers=student)
        response.raise_for_status()
        assert response.json()["status"]=="completed",response.json()
        course_id=int(root.split("/")[-1])
        if os.getenv("FOCUSFLOW_UI_EDGE_VIDEOS") == "1":
            # A second video with unrelated evidence and a different timestamp
            # exercises navigation via cross-video answer citations.
            second_path=settings.data_dir/"second.mp4"
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                            "color=c=blue:size=640x360:rate=24:duration=20","-c:v","libx264",
                            "-threads","2","-pix_fmt","yuv420p","-y",str(second_path)],check=True,timeout=30)
            second_data=second_path.read_bytes()
            second_path.unlink()
            response=client.post(root+"/uploads",headers=teacher,json={"filename":"second.mp4","size":len(second_data)})
            response.raise_for_status()
            second_upload=response.json()["id"]
            client.put(root+f"/uploads/{second_upload}/chunks?offset=0",headers=teacher,content=second_data).raise_for_status()
            response=client.post(root+"/video-batches",headers=teacher,json={"items":[{"title":"Binary search lesson","upload_id":second_upload,"authorized":True}]})
            response.raise_for_status()
            second=response.json()["items"][0]["video_id"]
            client.put(root+f"/videos/{second}/captions",headers=teacher,
                       json={"content":"WEBVTT\n\n00:00:12.000 --> 00:00:19.000\n二分搜尋需要已排序的資料，每次比較中間元素並縮小搜尋範圍。\n",
                             "duration_ms":20000}).raise_for_status()
            assert process_one(client.app.state.db,settings,client.app.state.ai,Transcriber())
            assert client.get(root+f"/videos/{second}",headers=student).json()["status"]=="completed"
        # Deterministic, source-supported cached quiz for UI grading coverage.
        # Set FOCUSFLOW_UI_LIVE_QUIZ=1 to test provider generation independently.
        if os.getenv("FOCUSFLOW_UI_LIVE_QUIZ") != "1":
            with client.app.state.db.transaction() as conn:
                segment=conn.execute("SELECT id FROM segments WHERE video_id=?",(video,)).fetchone()[0]
                revision=conn.execute("SELECT revision FROM courses WHERE id=?",(course_id,)).fetchone()[0]
                evidence=[segment]
                questions=[
                    {"question":"LEFT JOIN 保留哪一張表的全部資料列？","options":["左表","右表","皆不保留","只有配對列"],"correct_index":0,"explanation":"LEFT JOIN 保留左表所有資料列。","cited_ids":evidence},
                    {"question":"沒有配對時，右表欄位填入什麼？","options":["NULL","0","空字串","任意值"],"correct_index":0,"explanation":"沒有配對的右表欄位填入 NULL。","cited_ids":evidence},
                    {"question":"左表中沒有配對的資料列是否保留？","options":["是","否","只保留右表","教材未提及"],"correct_index":0,"explanation":"左表所有資料列都會保留。","cited_ids":evidence},
                ]
                conn.execute("INSERT INTO quizzes(course_id,video_id,revision,status,content,updated_at) VALUES(?,?,?,'ready',?,?)",
                             (course_id,video,revision,json.dumps({"questions":questions},ensure_ascii=False),int(time.time())))

        if demo_media:
            from scripts.render_tutorial_sample import SCRIPT
            with client.app.state.db.transaction() as conn:
                revision=conn.execute("SELECT revision FROM courses WHERE id=?",(course_id,)).fetchone()[0]
                owner=conn.execute("SELECT owner_id FROM courses WHERE id=?",(course_id,)).fetchone()[0]
                segment=conn.execute("SELECT id FROM segments WHERE video_id=?",(video,)).fetchone()[0]
                now=int(time.time())
                script_id=conn.execute("INSERT INTO short_scripts(course_id,owner_id,topic,status,current_version,created_at) VALUES(?,?,?,'approved',1,?)",
                                       (course_id,owner,SCRIPT["title"],now)).lastrowid
                script={**SCRIPT,"scenes":[{**scene,"visual":"課程重點","cited_ids":[segment]} for scene in SCRIPT["scenes"]]}
                evidence=[{"id":segment,"video_id":video,"title":"JOIN lesson","start_ms":2000,"end_ms":15000,
                           "text":"LEFT JOIN 保留左表所有資料列，沒有配對的右表欄位填入 NULL。"}]
                conn.execute("INSERT INTO short_versions(script_id,version,revision,evidence,content,feedback,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
                             (script_id,1,revision,json.dumps(evidence,ensure_ascii=False),json.dumps(script,ensure_ascii=False),"",owner,now))
            # Seed the known rendered tutorial through the actual upload and approval APIs.
            # The teacher acceptance test independently generates a new MP4 with real TTS.
            response=client.post(root+"/uploads",headers=teacher,json={"filename":"short.mp4","size":len(data)})
            response.raise_for_status()
            short_upload=response.json()["id"]
            client.put(root+f"/uploads/{short_upload}/chunks?offset=0",headers=teacher,content=data).raise_for_status()
            response=client.post(root+f"/short-scripts/{script_id}/assets",headers=teacher,
                                 json={"version":1,"title":SCRIPT["title"],"upload_id":short_upload,"ai_disclosed":True,"consent":True})
            response.raise_for_status()
            asset=root+f"/short-assets/{response.json()['id']}"
            prepared=client.post(asset+"/prepare-local",headers=teacher)
            prepared.raise_for_status()
            client.post(asset+"/review",headers=teacher,json={"version":prepared.json()["review_version"],"decision":"approve"}).raise_for_status()
            media=client.get(asset+"/media",headers=student)
            media.raise_for_status()
            assert media.content==data
            assert client.get("/shorts",headers=student).json()["items"]
    path.unlink()
    print("Synthetic accounts, video and live embeddings ready.")


if __name__=="__main__":
    main()
