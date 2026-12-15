import subprocess
from urllib.parse import parse_qs,urlsplit

from backend.line_login import LineLogin
from backend.multimodal import MultimodalProvider
from backend.recut import render_recut
from backend.short_assets import maintain_youtube
from backend.short_studio import process_script_generation
from test_qa import prepare,conversation,ask
from test_session import account,headers
from test_short_assets import approved,new_asset
from test_short_scripts import setup_script


def test_course_insights_and_resource_isolation(client):
    ai,teacher,student,course=prepare(client)
    _,outsider=account(client)
    _,admin=account(client,"admin")
    root=f"/courses/{course}"
    for _ in range(2):
        assert ask(client,student,course,conversation(client,student,course)).json()["status"]=="answered"
    items=client.get(root+"/faqs",headers=headers(student)).json()["items"]
    assert len(items)==1 and items[0]["hit_count"]==1
    stats=client.get(root+"/learning-stats",headers=headers(teacher)).json()
    assert stats["questions"]==2 and stats["segments"]>=1 and stats["top_segments"][0]["count"]==2
    assert client.get(root+"/learning-stats",headers=headers(student)).status_code==403
    assert client.get(root+"/faqs",headers=headers(outsider)).status_code==404
    entry={"title":"SQL 教材","url":"https://example.org/sql","keywords":"JOIN,SQL"}
    assert client.post(root+"/learning-resources",headers=headers(student),json=entry).status_code==403
    created=client.post(root+"/learning-resources",headers=headers(teacher),json=entry)
    assert created.status_code==201,created.text
    found=client.post(root+"/extended-resources",headers=headers(student),json={"question":"LEFT JOIN"}).json()
    assert found["items"]==[{"title":entry["title"],"url":entry["url"]}]
    assert client.post(root+"/extended-resources",headers=headers(outsider),json={"question":"JOIN"}).status_code==404
    assert client.delete(root+"/learning-resources/"+str(created.json()["id"]),headers=headers(teacher)).status_code==204
    assert client.get("/admin/video-library",headers=headers(student)).status_code==403
    library=client.get("/admin/video-library",headers=headers(admin)).json()["items"]
    assert len(library)==1 and library[0]["segment_count"]>=1
    assert client.get("/admin/learning-stats",headers=headers(admin)).json()["web_questions"]==2
    assert client.get("/admin/youtube-jobs",headers=headers(admin)).status_code==200


def test_line_login_missing_and_single_use_session(client):
    _,student=account(client)
    _,outsider=account(client)
    client.app.state.line_login=LineLogin()
    assert client.post("/line/login/start",headers=headers(student),json={}).status_code==503

    class Provider:
        configured=True
        channel_id="123"
        redirect_uri="https://example.test/app/?line_callback=1"
        def exchange(self,code,verifier,nonce):
            assert code=="authorization-code" and len(verifier)>32 and len(nonce)>32
            return "synthetic-line-user"

    client.app.state.line_login=Provider()
    started=client.post("/line/login/start",headers=headers(student),json={})
    assert started.status_code==200,started.text
    params=parse_qs(urlsplit(started.json()["url"]).query)
    assert params["code_challenge_method"]==["S256"]
    body={"state":params["state"][0],"code":"authorization-code"}
    assert client.post("/line/login/complete",headers=headers(outsider),json=body).status_code==400
    assert client.post("/line/login/complete",headers=headers(student),json=body).json()["linked"]
    assert client.post("/line/login/complete",headers=headers(student),json=body).status_code==400
    assert client.get("/line/binding",headers=headers(student)).json()["linked"]


def test_multimodal_unconfigured(client):
    _,teacher,student,course=prepare(client)
    client.app.state.multimodal=MultimodalProvider()
    root=f"/courses/{course}"
    assert client.get(root+"/multimodal-status",headers=headers(student)).json()=={"configured":False,"vectors":0}
    assert client.post(root+"/multimodal-search",headers=headers(student),json={"question":"SQL"}).status_code==503
    _,outsider=account(client)
    assert client.get(root+"/multimodal-status",headers=headers(outsider)).status_code==404


def test_short_generation_queue_and_cancel(client):
    ai,teacher,student,course,root,topic=setup_script(client)
    auth=headers(teacher)
    job=client.post(root+"/short-generations",headers=auth,json={"topic":topic})
    assert job.status_code==202,job.text
    identifier=job.json()["id"]
    assert client.post(root+f"/short-generations/{identifier}/cancel",headers=auth).json()["status"]=="cancelled"
    assert not process_script_generation(client.app.state.db,ai)
    assert client.post(root+"/short-generations",headers=auth,json={"topic":topic}).status_code==202
    assert process_script_generation(client.app.state.db,ai)
    jobs=client.get(root+"/short-generations",headers=auth).json()["items"]
    assert jobs[0]["status"]=="completed",jobs


def test_unpublish_and_republish_remote(client):
    teacher,student,course,root,script_id,youtube=approved(client)
    auth=headers(teacher)
    url=new_asset(client,teacher,root,script_id)
    asset=client.post(url+"/upload",headers=auth).json()
    published=client.post(url+"/review",headers=auth,json={"version":asset["review_version"],"decision":"approve"}).json()
    assert published["status"]=="published"
    archived=client.post(url+"/unpublish",headers=auth,json={"version":published["review_version"]}).json()
    assert archived["status"]=="archived"
    assert not client.get("/shorts",headers=headers(student)).json()["items"]
    assert client.post(url+"/republish",headers=auth,json={"version":archived["review_version"]}).status_code==409
    maintain_youtube(client.app.state.db,youtube)
    youtube.unlisted=lambda identifier: None
    restored=client.post(url+"/republish",headers=auth,json={"version":archived["review_version"]})
    assert restored.status_code==200,restored.text
    assert client.get("/shorts",headers=headers(student)).json()["items"]


def test_recut_real_ffmpeg(tmp_path):
    import imageio_ffmpeg
    source=tmp_path/"source.mp4"
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","testsrc2=size=320x240:rate=24","-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","3","-c:v","libx264","-c:a","aac","-y",str(source)],check=True,timeout=30)
    output=tmp_path/"portrait.mp4"
    render_recut([{"path":source,"start_ms":0,"end_ms":2500,"title":"SQL","text":"LEFT JOIN 保留左表"}],output)
    assert output.stat().st_size>10000
    result=subprocess.run([ffmpeg,"-i",str(output),"-f","null","-"],capture_output=True,timeout=30,check=True)
    assert b"720x1280" in result.stderr and b"Audio: aac" in result.stderr
