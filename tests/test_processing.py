import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from backend.processing import Span, ProcessingError, claim_job, chunk_spans, finish_job, parse_captions, recover_stale
from backend.worker import Transcriber, process_one
from test_courses import create
from test_session import account, headers


CAPTIONS = "WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nLEFT JOIN 保留左表所有資料。\n"


class FakeAI:
    settings = SimpleNamespace(embedding_model="test-embed")

    def embed(self,texts):
        return np.array([[1.,0.]]*len(texts),dtype=np.float32)


def upload_video(client, course, credential, data):
    root = f"/courses/{course}/uploads"
    started = client.post(root, headers=headers(credential), json={"filename":"lesson.mp4","size":len(data)})
    started.raise_for_status()
    identifier = started.json()["id"]
    client.put(root+f"/{identifier}/chunks?offset=0",headers=headers(credential),content=data).raise_for_status()
    return identifier


def synthetic_video():
    # Real two-second video, plus a distinct trailing free MP4 box for dedup isolation.
    import io
    import uuid
    import av
    data = io.BytesIO()
    with av.open(data,"w",format="mp4") as container:
        stream=container.add_stream("mpeg4",rate=1)
        stream.width=64
        stream.height=48
        stream.pix_fmt="yuv420p"
        for _ in range(2):
            frame=av.VideoFrame.from_ndarray(np.zeros((48,64,3),dtype=np.uint8),format="rgb24")
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    return data.getvalue()+bytes([0,0,0,24])+b"free"+uuid.uuid4().bytes


def create_video(client, course, credential, **source):
    if not source:
        source={"upload_id":upload_video(client,course,credential,synthetic_video())}
    response=client.post(f"/courses/{course}/video-batches",headers=headers(credential),
                         json={"items":[{"title":"SQL","authorized":True,**source}]})
    assert response.status_code==201,response.text
    return response.json()["items"][0]["video_id"]


def caption(client,course,video,credential):
    return client.put(f"/courses/{course}/videos/{video}/captions",headers=headers(credential),
                      json={"content":CAPTIONS,"duration_ms":2000})


def test_caption_validation_and_chunks():
    assert parse_captions(CAPTIONS)==[Span(0,1500,"LEFT JOIN 保留左表所有資料。")]
    assert parse_captions("1\n00:00:01,000 --> 00:00:02,000\nhello\n")[0].start_ms==1000
    for invalid in ("garbage","00:00:00.000 -->\na","00:00:02.000 --> 00:00:01.000\na"):
        with pytest.raises(ProcessingError):
            parse_captions(invalid)
    spans=[Span(i*10000,(i+1)*10000,"句子") for i in range(7)]
    assert len(chunk_spans(spans))==2


def test_worker_caption_and_notification(client):
    _,teacher=account(client,"teacher")
    body,student=account(client)
    course=create(client,teacher,status="published")
    root=f"/courses/{course}"
    client.post(root+"/enrollments",headers=headers(teacher),json={"email":body["email"]})
    video=create_video(client,course,teacher)
    assert caption(client,course,video,teacher).status_code==200
    db=client.app.state.db
    assert process_one(db,client.app.state.settings,FakeAI(),Transcriber())
    assert not process_one(db,client.app.state.settings,FakeAI(),Transcriber())
    result=client.get(root+f"/videos/{video}",headers=headers(student)).json()
    assert result["status"]=="completed"
    assert result["duration_ms"]==2000
    with db.connect() as conn:
        segment=conn.execute("SELECT * FROM segments WHERE video_id=?",(video,)).fetchone()
        assert segment["model"]=="test-embed" and segment["dimension"]==2
        assert conn.execute("SELECT count(*) FROM segments_fts WHERE segments_fts MATCH '左表'").fetchone()[0]==1
        assert conn.execute("SELECT count(*) FROM notifications WHERE kind='video_ready'").fetchone()[0]==1


def test_stale_worker_retry_and_shared_video(client):
    _,teacher=account(client,"teacher")
    _,outsider=account(client,"teacher")
    course=create(client,teacher)
    other=create(client,teacher,"other")
    third=create(client,outsider,"outsider")
    video=create_video(client,course,teacher)
    db=client.app.state.db
    job=claim_job(db)
    assert job["attempt"]==1
    assert recover_stale(db,age=-1)==1
    assert not finish_job(db,job,parse_captions(CAPTIONS),2000,FakeAI())
    root=f"/courses/{course}/videos/{video}"
    assert client.post(root+"/retry",headers=headers(teacher)).status_code==200
    assert client.post(root+"/retry",headers=headers(teacher)).status_code==409
    assert caption(client,course,video,teacher).status_code==200
    assert process_one(db,client.app.state.settings,FakeAI(),Transcriber())
    assert client.post(f"/courses/{third}/videos/{video}/attach",headers=headers(outsider)).status_code==403
    assert client.post(f"/courses/{other}/videos/{video}/attach",headers=headers(teacher)).status_code==200
    assert client.delete(root+"/attach",headers=headers(teacher)).status_code==204
    assert client.get(root,headers=headers(teacher)).status_code==404
    assert client.delete(f"/courses/{other}/videos/{video}",headers=headers(teacher)).status_code==204
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM segments").fetchone()[0]==0
        assert conn.execute("SELECT count(*) FROM segments_fts WHERE segments_fts MATCH '左表'").fetchone()[0]==0


def test_real_local_video_with_captions(client,tmp_path):
    ffmpeg=pytest.importorskip("imageio_ffmpeg")
    pytest.importorskip("av")
    path=tmp_path/"synthetic.mp4"
    subprocess.run([ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                    "color=c=blue:s=160x90:d=2","-c:v","mpeg4","-y",str(path)],check=True,timeout=15)
    data=path.read_bytes()
    _,teacher=account(client,"teacher")
    course=create(client,teacher)
    root=f"/courses/{course}"
    started=client.post(root+"/uploads",headers=headers(teacher),json={"filename":path.name,"size":len(data)}).json()
    assert client.put(root+f"/uploads/{started['id']}/chunks?offset=0",headers=headers(teacher),content=data).status_code==200
    video=create_video(client,course,teacher,upload_id=started["id"])
    assert caption(client,course,video,teacher).status_code==200
    assert process_one(client.app.state.db,client.app.state.settings,FakeAI(),Transcriber())
    result=client.get(root+f"/videos/{video}",headers=headers(teacher)).json()
    assert result["status"]=="completed",result
    assert result["duration_ms"]==2000
    media=client.get(root+f"/videos/{video}/media",headers={**headers(teacher),"Range":"bytes=0-15"})
    assert media.status_code==206 and media.content==data[:16]
