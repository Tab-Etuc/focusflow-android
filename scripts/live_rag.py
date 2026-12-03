"""Live provider + SQLite + real MP4 smoke; synthetic data only."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import uuid

from fastapi.testclient import TestClient
import imageio_ffmpeg

from backend.config import Settings
from backend.main import create_app
from backend.worker import process_one, Transcriber


def main():
    with TemporaryDirectory(prefix="focusflow-live-") as tmp:
        directory=Path(tmp)
        settings=replace(Settings.from_env(),data_dir=directory)
        path=directory/"lesson.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi",
                        "-i","color=c=blue:s=160x90:d=2","-c:v","mpeg4","-y",str(path)],check=True,timeout=20)
        with TestClient(create_app(settings)) as client:
            def account(role):
                email=uuid.uuid4().hex+"@example.test"
                body={"name":"Synthetic "+role,"email":email,"password":uuid.uuid4().hex}
                response=client.post("/auth/register",json=body)
                response.raise_for_status()
                with client.app.state.db.transaction() as conn:
                    conn.execute("UPDATE users SET role=? WHERE email=?",(role,email))
                return email,{"Authorization":"Bearer "+response.json()["access_token"]}

            _,teacher=account("teacher")
            email,student=account("student")
            course=client.post("/courses",headers=teacher,json={"name":"Synthetic SQL","status":"published"}).json()["id"]
            root=f"/courses/{course}"
            client.post(root+"/enrollments",headers=teacher,json={"email":email}).raise_for_status()
            data=path.read_bytes()
            upload=client.post(root+"/uploads",headers=teacher,json={"filename":"lesson.mp4","size":len(data)}).json()["id"]
            client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=teacher,content=data).raise_for_status()
            video=client.post(root+"/video-batches",headers=teacher,
                              json={"items":[{"title":"JOIN","upload_id":upload,"authorized":True}]}).json()["items"][0]["video_id"]
            client.put(root+f"/videos/{video}/captions",headers=teacher,
                       json={"content":"WEBVTT\n\n00:00:00.000 --> 00:00:01.900\nLEFT JOIN 保留左表所有資料列，沒有配對的右表欄位填入 NULL。\n",
                             "duration_ms":2000}).raise_for_status()
            start=time.monotonic()
            assert process_one(client.app.state.db,settings,client.app.state.ai,Transcriber())
            index_ms=round((time.monotonic()-start)*1000)
            status=client.get(root+f"/videos/{video}",headers=student)
            status.raise_for_status()
            assert status.json()["status"]=="completed"
            conversation=client.post(root+"/conversations",headers=student).json()["id"]
            start=time.monotonic()
            answer=client.post(root+f"/conversations/{conversation}/messages",headers=student,
                               json={"question":"LEFT JOIN 保留哪張表？"}).json()
            answer_ms=round((time.monotonic()-start)*1000)
            assert answer["status"]=="answered" and "左表" in answer["answer"],answer
            assert answer["citations"][0]["video_id"]==video and answer["citations"][0]["start_ms"]==0
            media=client.get(root+f"/videos/{video}/media",headers={**student,"Range":"bytes=0-15"})
            assert media.status_code==206 and media.content==data[:16]
            second=client.post(root+"/conversations",headers=student).json()["id"]
            start=time.monotonic()
            cached=client.post(root+f"/conversations/{second}/messages",headers=student,
                               json={"question":"LEFT JOIN 保留哪張表？"}).json()
            cache_ms=round((time.monotonic()-start)*1000)
            assert cached["answer"]==answer["answer"]
            third=client.post(root+"/conversations",headers=student).json()["id"]
            refusal=client.post(root+f"/conversations/{third}/messages",headers=student,
                                json={"question":"法國首都是哪裡？"}).json()
            assert refusal["status"]=="refused" and not refusal["citations"],refusal
            quiz_path=root+f"/videos/{video}/quiz"
            quiz_response=client.post(quiz_path,headers=student)
            quiz_response.raise_for_status()
            quiz=quiz_response.json()
            assert len(quiz["questions"])==3 and "correct_index" not in quiz_response.text
            grade=client.post(quiz_path+f"/{quiz['id']}/grade",headers=student,json={"answers":[0,1,2]})
            grade.raise_for_status()
            assert grade.json()["total"]==3 and all(item["citations"] for item in grade.json()["items"])
            print(json.dumps({"quiz":quiz,"grading":grade.json()},ensure_ascii=False))
            print(json.dumps({"index_ms":index_ms,"answer_ms":answer_ms,"cache_ms":cache_ms,
                              "answer":answer["answer"],"citation_start_ms":answer["citations"][0]["start_ms"],
                              "refusal":refusal["status"],"range_http":media.status_code},ensure_ascii=False))


if __name__=="__main__":
    main()
