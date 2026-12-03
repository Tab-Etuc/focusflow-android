from io import BytesIO

from PIL import Image

from test_session import account, headers


def test_report_screenshots_private_and_admin_review(client):
    _,student=account(client)
    _,outsider=account(client)
    _,admin=account(client,"admin")
    buffer=BytesIO()
    Image.new("RGB",(50,40),"green").save(buffer,format="PNG")
    file=("files",("screen.png",buffer.getvalue(),"image/png"))
    data={"category":"功能","severity":"high","description":"播放錯誤"}
    assert client.post("/reports",headers=headers(admin),data=data,files=[file]).status_code==403
    assert client.post("/reports",headers=headers(student),data=data,files=[file]*4).status_code==422
    created=client.post("/reports",headers=headers(student),data=data,files=[file])
    assert created.status_code==201,created.text
    path=f"/reports/{created.json()['id']}"
    detail=client.get(path,headers=headers(student)).json()
    assert len(detail["images"])==1
    asset=path+f"/images/{detail['images'][0]}"
    assert client.get(asset,headers=headers(student)).status_code==200
    assert client.get(asset,headers=headers(outsider)).status_code==404
    assert client.get(asset,headers=headers(admin)).status_code==200
    assert client.patch(path,headers=headers(student),json={"status":"resolved"}).status_code==403
    assert client.patch(path,headers=headers(admin),json={"status":"resolved","note":"已修正"}).status_code==200
    assert client.get(path,headers=headers(student)).json()["status"]=="resolved"
    assert client.get("/reports",headers=headers(outsider)).json()["items"]==[]
