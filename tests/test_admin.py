import uuid

from test_courses import create
from test_qa import prepare
from test_session import account, headers, login


def test_admin_manage_user_and_revoke_sessions(client):
    _,admin=account(client,"admin")
    _,student=account(client)
    auth=headers(admin)
    body={"name":"New Teacher","email":"teacher@example.test","password":uuid.uuid4().hex,"role":"teacher"}
    assert client.post("/admin/users",headers=headers(student),json=body).status_code==403
    created=client.post("/admin/users",headers=auth,json=body)
    assert created.status_code==201,created.text
    identifier=created.json()["id"]
    assert "password" not in created.json()
    signed_in=login(client,body)
    assert signed_in.status_code==200
    assert client.get("/admin/users?role=teacher",headers=auth).json()["items"][0]["id"]==identifier
    assert client.patch(f"/admin/users/{identifier}",headers=auth,json={"active":False}).status_code==200
    assert client.get("/auth/me",headers=headers(signed_in.json()["access_token"])).status_code==401
    assert login(client,body).status_code==403
    own=client.get("/auth/me",headers=auth).json()["id"]
    assert client.patch(f"/admin/users/{own}",headers=auth,json={"active":False}).status_code==409


def test_role_dashboards_are_scoped(client):
    _,teacher,student,course=prepare(client)
    _,outsider=account(client,"teacher")
    _,admin=account(client,"admin")
    create(client,outsider,"private",status="published")
    result=client.get("/dashboard",headers=headers(student)).json()
    assert result["courses"]==1 and result["videos"]==1 and result["unread"]==1
    assert client.get("/dashboard",headers=headers(teacher)).json()["courses"]==1
    overview=client.get("/dashboard",headers=headers(admin)).json()
    assert overview["courses"]==2 and overview["services"]["database"]=="ready"
    assert overview["recent_events"]
