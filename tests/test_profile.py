from io import BytesIO
import hashlib
import hmac
import uuid

from PIL import Image

from test_session import account,headers,login


class FakeMailer:
    configured=True

    def __init__(self):
        self.sent=[]
        self.key=uuid.uuid4().bytes

    def digest(self,user_id,code):
        return hmac.new(self.key,f"{user_id}:{code}".encode(),hashlib.sha256).hexdigest()

    def send(self,email,code):
        self.sent.append((email,code))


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


def test_reset_code_limit_and_one_time_session_revocation(client):
    body,credential=account(client)
    client.app.state.mailer=FakeMailer()
    mailer=client.app.state.mailer
    path="/auth/reset"
    assert client.post(path+"/request",json={"email":body["email"]}).status_code==200
    code=mailer.sent[0][1]
    wrong="000000" if code!="000000" else "000001"
    new_phrase=uuid.uuid4().hex
    payload={"email":body["email"],"code":wrong,"new_password":new_phrase}
    for _ in range(5):
        assert client.post(path+"/confirm",json=payload).status_code==400
    assert client.post(path+"/confirm",json={**payload,"code":code}).status_code==400
    with client.app.state.db.transaction() as conn:
        assert conn.execute("SELECT attempts FROM password_resets").fetchone()[0]==5
        conn.execute("UPDATE password_resets SET created_at=0")
    assert client.post(path+"/request",json={"email":body["email"]}).status_code==200
    valid={**payload,"code":mailer.sent[-1][1]}
    assert client.post(path+"/confirm",json=valid).status_code==200
    assert client.post(path+"/confirm",json=valid).status_code==400
    assert client.get("/auth/me",headers=headers(credential)).status_code==401
    assert login(client,{**body,"password":new_phrase}).status_code==200
