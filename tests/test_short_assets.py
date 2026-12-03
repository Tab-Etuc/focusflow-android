from backend.ai import ProviderError
from backend.short_assets import maintain_youtube
from test_session import headers, account
from test_short_scripts import setup_script


class FakeYouTube:
    configured=True
    def __init__(self):
        self.mode="ok"
        self.uploads=0
        self.privates=[]
        self.visible=True
    def upload(self,path,title,description,disclosed):
        self.uploads+=1
        assert path.is_file() and disclosed
        if self.mode!="ok":
            raise ProviderError(self.mode)
        return f"vid{self.uploads:08d}"
    def playable(self,identifier):
        return self.visible
    def close(self):
        pass
    def private(self,identifier):
        if self.mode=="privacy_fail":
            raise ProviderError("youtube_privacy_failed")
        self.privates.append(identifier)


def approved(client):
    _,teacher,student,course,root,topic=setup_script(client)
    script=client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":topic}).json()
    client.post(root+f"/short-scripts/{script['id']}/review",headers=headers(teacher),json={"version":1,"action":"approve"})
    youtube=FakeYouTube()
    client.app.state.youtube=youtube
    return teacher,student,course,root,script["id"],youtube


def new_asset(client,teacher,root,script_id):
    data=b"\x00\x00\x00\x18ftypmp42"+b"x"*30
    up=client.post(root+"/uploads",headers=headers(teacher),json={"filename":"short.mp4","size":len(data)}).json()["id"]
    client.put(root+f"/uploads/{up}/chunks?offset=0",headers=headers(teacher),content=data)
    url=root+f"/short-scripts/{script_id}/assets"
    body={"version":1,"title":"JOIN","upload_id":up,"ai_disclosed":True,"consent":True}
    assert client.post(url,headers=headers(teacher),json={**body,"consent":False}).status_code==422
    response=client.post(url,headers=headers(teacher),json=body)
    assert response.status_code==201,response.text
    return root+f"/short-assets/{response.json()['id']}"


def test_asset_approve_and_wall(client):
    teacher,student,course,root,script_id,youtube=approved(client)
    url=new_asset(client,teacher,root,script_id)
    assert client.get("/shorts",headers=headers(student)).json()["items"]==[]
    uploaded=client.post(url+"/upload",headers=headers(teacher)).json()
    assert uploaded["status"]=="uploaded"
    assert client.post(url+"/review",headers=headers(teacher),json={"version":1,"decision":"approve"}).status_code==409
    youtube.visible=False
    review={"version":uploaded["review_version"],"decision":"approve"}
    assert client.post(url+"/review",headers=headers(teacher),json=review).status_code==409
    youtube.visible=True
    assert client.post(url+"/review",headers=headers(teacher),json=review).json()["status"]=="published"
    assert client.get("/shorts",headers=headers(student)).json()["items"][0]["youtube_id"]==uploaded["youtube_id"]
    _,outsider=account(client)
    assert client.get("/shorts",headers=headers(outsider)).json()["items"]==[]
    assert client.get("/shorts?cursor=bad",headers=headers(student)).status_code==422
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE short_assets SET checked_at=0")
    youtube.visible=False
    maintain_youtube(client.app.state.db,youtube)
    assert client.get("/shorts",headers=headers(student)).json()["items"]==[]


def test_unknown_upload_never_retried_and_rejection_cleanup(client):
    teacher,student,course,root,script_id,youtube=approved(client)
    url=new_asset(client,teacher,root,script_id)
    youtube.mode="youtube_upload_unknown"
    assert client.post(url+"/upload",headers=headers(teacher)).json()["status"]=="upload_unknown"
    assert client.post(url+"/upload",headers=headers(teacher)).status_code==409
    assert youtube.uploads==1
    url=new_asset(client,teacher,root,script_id)
    youtube.mode="ok"
    asset=client.post(url+"/upload",headers=headers(teacher)).json()
    body={"version":asset["review_version"],"decision":"reject"}
    assert client.post(url+"/review",headers=headers(teacher),json=body).status_code==422
    youtube.mode="privacy_fail"
    rejected=client.post(url+"/review",headers=headers(teacher),json={**body,"reason":"請補字幕"}).json()
    assert rejected["status"]=="rejected" and rejected["error"]=="youtube_privacy_failed"
    assert client.get("/shorts",headers=headers(student)).json()["items"]==[]
    notices=client.get("/notifications",headers=headers(teacher)).json()["items"]
    assert any(n["kind"]=="short_rejected" for n in notices)
    youtube.mode="ok"
    maintain_youtube(client.app.state.db,youtube)
    assert asset["youtube_id"] in youtube.privates
