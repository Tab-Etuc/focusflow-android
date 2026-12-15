"""Regression tests for playback-independent security and worker races."""
import time
from urllib.parse import parse_qs,urlsplit

import numpy as np
import pytest

from backend.ai import ProviderError
from backend.line_login import LineLogin
from backend.multimodal import process_multimodal
from backend.processing import claim_job, finish_job, parse_captions
from backend.short_assets import maintain_youtube
from backend.transcript_checkpoint import TranscriptCheckpoint, normalize_spans
from test_processing import CAPTIONS, create_video
from test_qa import prepare
from test_session import account,headers
from test_short_assets import approved,new_asset


def test_line_unbind_during_exchange(client):
    _,student=account(client)
    auth=headers(student)

    class Provider:
        configured=True
        channel_id="123"
        redirect_uri="https://example.test/app/?line_callback=1"
        def exchange(self,code,verifier,nonce):
            assert client.delete("/line/binding",headers=auth).status_code==204
            return "synthetic-line-user"

    client.app.state.line_login=Provider()
    response=client.post("/line/login/start",headers=auth,json={})
    state=parse_qs(urlsplit(response.json()["url"]).query)["state"][0]
    result=client.post("/line/login/complete",headers=auth,json={"state":state,"code":"authorization-code"})
    assert result.status_code==400,result.text
    assert client.get("/line/binding",headers=auth).json()["linked"] is False


def test_recut_withdrawal_during_upload_does_not_publish(client):
    teacher,student,course,root,script_id,youtube=approved(client)
    auth=headers(teacher)
    url=new_asset(client,teacher,root,script_id)
    assert client.put(root+"/media-consent",headers=auth,json={"terms_version":1,"granted":True}).status_code==200
    db=client.app.state.db
    with db.transaction() as conn:
        conn.execute("UPDATE short_assets SET production_mode='recut' WHERE id=?",(int(url.rsplit("/",1)[1]),))
    original=youtube.upload
    def upload_and_withdraw(*args):
        assert client.put(root+"/media-consent",headers=auth,json={"terms_version":1,"granted":False}).status_code==200
        return original(*args)
    youtube.upload=upload_and_withdraw
    result=client.post(url+"/upload",headers=auth)
    assert result.status_code==200,result.text
    assert result.json()["status"]=="archived" and not result.json()["can_republish"]
    maintain_youtube(db,youtube)
    with db.snapshot() as conn:
        row=conn.execute("SELECT * FROM short_assets").fetchone()
        assert row["status"]=="uploaded" and row["published_at"] is None
        assert row["youtube_id"] in youtube.privates
    assert client.put(root+"/media-consent",headers=auth,json={"terms_version":1,"granted":True}).status_code==200
    assert client.post(url+"/republish",headers=auth,json={"version":result.json()["review_version"]}).status_code==409
    assert not client.get("/shorts",headers=headers(student)).json()["items"]


def test_multimodal_cancel_then_retry_isolated(client,monkeypatch):
    ai,teacher,student,course=prepare(client,with_video=False)
    root=f"/courses/{course}"
    auth=headers(teacher)
    data=b"\x00\x00\x00\x18ftypmp42"+b"x"*30
    upload=client.post(root+"/uploads",headers=auth,json={"filename":"sample.mp4","size":len(data)}).json()["id"]
    assert client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=auth,content=data).status_code==200
    video=create_video(client,course,teacher,upload_id=upload)
    db=client.app.state.db
    assert finish_job(db,claim_job(db),parse_captions(CAPTIONS),2000,ai)
    path=root+f"/videos/{video}/multimodal"
    monkeypatch.setattr("backend.multimodal.extract_media",lambda *a:[("video","video/mp4",b"media"),("audio","audio/wav",b"audio")])
    class Provider:
        configured=True
        model="test"
        dimension=2
        calls=0
        def embed(self,**kwargs):
            self.calls+=1
            if self.calls==1:
                assert client.delete(path,headers=auth).status_code==204
                assert client.post(path,headers=auth,json={"consent":True}).status_code==202
            return np.array([1.,0.],dtype="<f4")
    provider=Provider()
    client.app.state.multimodal=provider
    assert client.post(path,headers=auth,json={"consent":True}).status_code==202
    assert process_multimodal(db,client.app.state.settings,provider)
    assert provider.calls==1
    assert client.get(path,headers=auth).json()["status"]=="pending"
    assert process_multimodal(db,client.app.state.settings,provider)
    assert client.get(path,headers=auth).json()["vectors"]==2
    found=client.post(root+"/multimodal-search",headers=headers(student),json={"question":"SQL"})
    assert found.status_code==200,found.text
    assert {item["modality"] for item in found.json()["items"]}=={"audio","video"}
    assert client.delete(path,headers=headers(student)).status_code==403
    assert client.delete(path,headers=auth).status_code==204
    assert client.get(root+"/multimodal-status",headers=headers(student)).json()["vectors"]==0


def test_transcript_checkpoints_resume_and_hierarchy(client):
    ai,teacher,student,course=prepare(client,with_video=False)
    video=create_video(client,course,teacher,youtube_url="https://youtu.be/abcdefghijk")
    db=client.app.state.db
    job=claim_job(db)
    checkpoint=TranscriptCheckpoint(db,job)
    original=parse_captions(CAPTIONS)
    spans=normalize_spans(original,{"left join":"LEFT JOIN"})
    checkpoint.save(0,spans)
    with db.transaction() as conn:
        conn.execute("UPDATE videos SET status='failed' WHERE id=?",(video,))
    root=f"/courses/{course}/videos/{video}"
    assert client.post(root+"/retry",headers=headers(teacher)).status_code==200
    new=claim_job(db)
    resumed=TranscriptCheckpoint(db,new)
    assert resumed.load(0)==spans
    with pytest.raises(Exception,match="worker_lease_expired"):
        checkpoint.save(1,spans)
    assert finish_job(db,new,spans,2000,ai)
    with db.snapshot() as conn:
        assert conn.execute("SELECT COUNT(*) FROM segment_parents WHERE video_id=?",(video,)).fetchone()[0]==1
        assert conn.execute("SELECT COUNT(*) FROM segment_parent_children").fetchone()[0]==1
