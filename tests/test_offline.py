import hashlib
import subprocess
import time

import pytest

from backend.worker import Transcriber, process_one
from test_courses import create
from test_processing import FakeAI, caption, create_video
from test_session import account, headers


def test_offline_lease_requires_opt_in_and_active_enrollment(client,tmp_path):
    ffmpeg=pytest.importorskip("imageio_ffmpeg")
    pytest.importorskip("av")
    path=tmp_path/"offline.mp4"
    subprocess.run([ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                    "color=c=blue:s=160x90:d=2","-c:v","mpeg4","-y",str(path)],check=True,timeout=15)
    data=path.read_bytes()
    _,teacher=account(client,"teacher")
    _,other_teacher=account(client,"teacher")
    body,student=account(client)
    _,outsider=account(client)
    course=create(client,teacher,status="published")
    root=f"/courses/{course}"
    enrolled=client.post(root+"/enrollments",headers=headers(teacher),json={"email":body["email"]}).json()["user_id"]
    upload=client.post(root+"/uploads",headers=headers(teacher),json={"filename":path.name,"size":len(data)}).json()["id"]
    assert client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=headers(teacher),content=data).status_code==200
    video=create_video(client,course,teacher,upload_id=upload)
    assert caption(client,course,video,teacher).status_code==200
    assert process_one(client.app.state.db,client.app.state.settings,FakeAI(),Transcriber())
    endpoint=root+f"/videos/{video}/offline-lease"
    policy=root+"/offline-policy"
    assert client.get(endpoint,headers=headers(student)).status_code==403
    assert client.put(policy,headers=headers(student),json={"enabled":True}).status_code==403
    assert client.put(policy,headers=headers(other_teacher),json={"enabled":True}).status_code==404
    assert client.put(policy,headers=headers(teacher),json={"enabled":True}).json()["version"]==1
    assert client.put(policy,headers=headers(teacher),json={"enabled":True}).json()["version"]==1
    assert client.get(endpoint,headers=headers(outsider)).status_code==404
    assert client.get(endpoint).status_code==401
    assert client.get(endpoint,headers=headers(teacher)).status_code==403
    response=client.get(endpoint+"?include_transcript=true",headers=headers(student))
    assert response.status_code==200,response.text
    assert response.headers["cache-control"]=="private, no-store"
    grant=response.json()
    assert grant["owner_id"]==enrolled and grant["size"]==len(data)
    assert grant["digest"]==hashlib.sha256(data).hexdigest()
    assert 0<grant["expires_at"]-grant["issued_at"]<=3600
    assert grant["transcript"][0]["text"].startswith("LEFT JOIN")
    assert "transcript" not in client.get(endpoint,headers=headers(student)).json()
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE sessions SET expires=? WHERE user_id=?",(int(time.time())+100,enrolled))
    assert client.get(endpoint,headers=headers(student)).json()["expires_at"]<=int(time.time())+100
    assert client.put(policy,headers=headers(teacher),json={"enabled":False}).json()["version"]==2
    assert client.get(endpoint,headers=headers(student)).status_code==403
    assert client.put(policy,headers=headers(teacher),json={"enabled":True}).json()["version"]==3
    assert client.delete(root+f"/enrollments/{enrolled}",headers=headers(teacher)).status_code==200
    assert client.get(endpoint,headers=headers(student)).status_code==404


def test_offline_does_not_download_youtube(client):
    _,teacher=account(client,"teacher")
    body,student=account(client)
    course=create(client,teacher,status="published")
    root=f"/courses/{course}"
    client.post(root+"/enrollments",headers=headers(teacher),json={"email":body["email"]})
    video=create_video(client,course,teacher,youtube_url="https://youtu.be/abcdefghijk")
    assert caption(client,course,video,teacher).status_code==200
    assert process_one(client.app.state.db,client.app.state.settings,FakeAI(),Transcriber())
    assert client.put(root+"/offline-policy",headers=headers(teacher),json={"enabled":True}).status_code==200
    assert client.get(root+f"/videos/{video}/offline-lease",headers=headers(student)).status_code==403
