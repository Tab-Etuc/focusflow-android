import base64
import hashlib
import hmac
import json
import uuid

from backend.line import LineClient
from test_qa import prepare
from test_session import headers


class FakeLine:
    configured=True
    bot_id="@example"

    def __init__(self):
        self.key=uuid.uuid4().hex
        self.client=LineClient(self.key,uuid.uuid4().hex,self.bot_id)
        self.replies=[]

    def verify(self,body,signature):
        return self.client.verify(body,signature)

    def reply(self,reply_id,messages):
        self.replies.append(messages)


def event(client,line,text,identifier,valid=True):
    body={"events":[{"type":"message","webhookEventId":identifier,"replyToken":uuid.uuid4().hex,
                     "source":{"type":"user","userId":"synthetic-line-user"},"message":{"type":"text","text":text}}]}
    raw=json.dumps(body).encode()
    sign=base64.b64encode(hmac.new(line.key.encode(),raw,hashlib.sha256).digest()).decode() if valid else "bad"
    return client.post("/line/webhook",content=raw,headers={"X-Line-Signature":sign,"Content-Type":"application/json"})


def test_line_binding_shared_quota_and_revocation(client):
    ai,teacher,student,course=prepare(client)
    fake=FakeLine()
    client.app.state.line=fake
    auth=headers(student)
    code=client.post("/line/bind-code",headers=auth,json={}).json()
    assert code["url"].startswith("https://line.me/")
    assert event(client,fake,code["message"],"bind-1",False).status_code==401
    assert event(client,fake,code["message"],"bind-1").status_code==200
    assert client.get("/line/binding",headers=auth).json()["linked"]
    assert event(client,fake,code["message"],"bind-1").status_code==200
    assert len(fake.replies)==1
    assert event(client,fake,"切換課程","select-1").status_code==200
    assert fake.replies[-1][0]["quickReply"]["items"][0]["action"]["text"]==f"課程 {course}"
    assert event(client,fake,f"課程 {course}","select-2").status_code==200
    assert event(client,fake,"LEFT JOIN 保留哪張表？","ask-1").status_code==200
    assert "左表" in fake.replies[-1][0]["text"]
    assert event(client,fake,"LEFT JOIN 保留哪張表？","ask-1").status_code==200
    assert client.get("/dashboard",headers=auth).json()["questions_today"]==1
    student_id=client.get("/auth/me",headers=auth).json()["id"]
    client.delete(f"/courses/{course}/enrollments/{student_id}",headers=headers(teacher))
    assert client.get("/line/binding",headers=auth).json()["course_id"] is None
    assert event(client,fake,"再問一題","ask-2").status_code==200
    assert "切換課程" in fake.replies[-1][0]["text"]
    assert client.delete("/line/binding",headers=auth).status_code==204
    assert not client.get("/line/binding",headers=auth).json()["linked"]
