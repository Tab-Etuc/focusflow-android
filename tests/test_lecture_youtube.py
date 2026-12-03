from test_session import account, headers
from test_short_assets import FakeYouTube
from backend.short_assets import maintain_youtube


def test_lecture_upload_and_private_cleanup(client):
    _,teacher=account(client,"teacher")
    _,outsider=account(client,"teacher")
    root="/courses/"+str(client.post("/courses",headers=headers(teacher),json={"name":"lecture"}).json()["id"])
    data=b"\x00\x00\x00\x18ftypmp42"+b"x"*30
    upload=client.post(root+"/uploads",headers=headers(teacher),json={"filename":"lecture.mp4","size":len(data)}).json()["id"]
    client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=headers(teacher),content=data)
    video=client.post(root+"/video-batches",headers=headers(teacher),json={"items":[{"title":"SQL","upload_id":upload,"authorized":True}]}).json()["items"][0]["video_id"]
    path=root+f"/videos/{video}"
    youtube=FakeYouTube()
    client.app.state.youtube=youtube
    assert client.post(path+"/youtube",headers=headers(teacher),json={"consent":True,"ai_disclosed":True}).status_code==409
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE videos SET status='completed' WHERE id=?",(video,))
    assert client.post(path+"/youtube",headers=headers(teacher),json={"consent":False}).status_code==422
    assert client.post(path+"/youtube",headers=headers(outsider),json={"consent":True}).status_code==404
    result=client.post(path+"/youtube",headers=headers(teacher),json={"consent":True,"ai_disclosed":True})
    assert result.status_code==200,result.text
    assert result.json()["status"]=="uploaded"
    assert client.post(path+"/youtube",headers=headers(teacher),json={"consent":True}).status_code==409
    assert client.delete(path,headers=headers(teacher)).status_code==204
    maintain_youtube(client.app.state.db,youtube)
    assert youtube.privates==[result.json()["youtube_id"]]
