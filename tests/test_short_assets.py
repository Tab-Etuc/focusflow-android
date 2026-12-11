from test_processing import synthetic_video
from test_session import headers, account
from test_short_scripts import setup_script


def approved(client):
    _,teacher,student,course,root,topic=setup_script(client)
    script=client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":topic}).json()
    client.post(root+f"/short-scripts/{script['id']}/review",headers=headers(teacher),json={"version":1,"action":"approve"})
    return teacher,student,course,root,script["id"]


def new_asset(client,teacher,root,script_id):
    data=synthetic_video()
    up=client.post(root+"/uploads",headers=headers(teacher),json={"filename":"short.mp4","size":len(data)}).json()["id"]
    client.put(root+f"/uploads/{up}/chunks?offset=0",headers=headers(teacher),content=data)
    url=root+f"/short-scripts/{script_id}/assets"
    body={"version":1,"title":"JOIN","upload_id":up,"ai_disclosed":True,"consent":True}
    assert client.post(url,headers=headers(teacher),json={**body,"consent":False}).status_code==422
    response=client.post(url,headers=headers(teacher),json=body)
    assert response.status_code==201,response.text
    return root+f"/short-assets/{response.json()['id']}"


def test_asset_approve_and_wall(client):
    teacher,student,course,root,script_id=approved(client)
    url=new_asset(client,teacher,root,script_id)
    assert client.get("/shorts",headers=headers(student)).json()["items"]==[]
    uploaded=client.post(url+"/prepare-local",headers=headers(teacher)).json()
    assert uploaded["status"]=="uploaded",uploaded
    assert client.post(url+"/review",headers=headers(teacher),json={"version":1,"decision":"approve"}).status_code==409
    review={"version":uploaded["review_version"],"decision":"approve"}
    assert client.get(url+"/media",headers=headers(student)).status_code==404
    assert client.post(url+"/review",headers=headers(teacher),json=review).json()["status"]=="published"
    assert client.get("/shorts",headers=headers(student)).json()["items"][0]["id"]==uploaded["id"]
    assert client.get(url+"/media",headers={**headers(student),"Range":"bytes=0-15"}).status_code==206
    _,outsider=account(client)
    assert client.get("/shorts",headers=headers(outsider)).json()["items"]==[]
    assert client.get(url+"/media",headers=headers(outsider)).status_code==404
    assert client.get("/shorts?cursor=bad",headers=headers(student)).status_code==422


def test_rejection_requires_reason_and_blocks_playback(client):
    teacher,student,course,root,script_id=approved(client)
    url=new_asset(client,teacher,root,script_id)
    asset=client.post(url+"/prepare-local",headers=headers(teacher)).json()
    assert asset["status"]=="uploaded"
    body={"version":asset["review_version"],"decision":"reject"}
    assert client.post(url+"/review",headers=headers(teacher),json=body).status_code==422
    rejected=client.post(url+"/review",headers=headers(teacher),json={**body,"reason":"請補字幕"}).json()
    assert rejected["status"]=="rejected"
    assert client.get("/shorts",headers=headers(student)).json()["items"]==[]
    assert client.get(url+"/media",headers=headers(student)).status_code==404
    notices=client.get("/notifications",headers=headers(teacher)).json()["items"]
    assert any(n["kind"]=="short_rejected" for n in notices)
