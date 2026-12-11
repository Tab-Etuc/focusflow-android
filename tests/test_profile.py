from io import BytesIO
import uuid

from PIL import Image

from test_session import account,headers,login


def test_profile_secure_changes_and_private_avatar(client):
    body,credential=account(client)
    auth=headers(credential)
    new_phrase=uuid.uuid4().hex
    assert client.patch("/me/profile",headers=auth,json={"new_password":new_phrase}).status_code==400
    result=client.patch("/me/profile",headers=auth,json={"name":"Updated","new_password":new_phrase,"current_password":body["password"]})
    assert result.status_code==200
    assert client.get("/auth/me",headers=auth).status_code==401
    auth=headers(result.json()["access_token"])
    assert client.get("/me/profile",headers=auth).json()["name"]=="Updated"
    image=BytesIO()
    Image.new("RGB",(40,40),"blue").save(image,format="PNG")
    assert client.put("/me/avatar",headers=auth,files={"file":("x.png",image.getvalue(),"image/png")}).status_code==200
    assert client.get("/me/avatar",headers=auth).headers["content-type"]=="image/webp"
    _,other=account(client)
    assert client.get("/me/avatar",headers=headers(other)).status_code==404
    assert client.put("/me/avatar",headers=auth,files={"file":("x.png",b"not image","image/png")}).status_code==422
