from test_qa import prepare
from test_session import account, headers


def test_notices_read_and_course_scope(client):
    _,teacher,student,course=prepare(client)
    student_auth=headers(student)
    first=client.get("/notifications",headers=student_auth).json()
    assert first["unread"]==1
    assert first["items"][0]["kind"]=="video_ready"
    identifier=first["items"][0]["id"]
    _,outsider=account(client)
    assert client.post(f"/notifications/{identifier}/read",headers=headers(outsider)).status_code==404
    assert client.post(f"/notifications/{identifier}/read",headers=student_auth).status_code==200
    assert client.get("/notifications",headers=student_auth).json()["unread"]==0
    student_id=client.get("/auth/me",headers=student_auth).json()["id"]
    assert client.delete(f"/courses/{course}/enrollments/{student_id}",headers=headers(teacher)).status_code==200
    assert client.get("/notifications",headers=student_auth).json()["items"]==[]


def test_admin_announcement_only_active_students(client):
    _,admin=account(client,"admin")
    _,student=account(client)
    disabled,disabled_credential=account(client)
    _,teacher=account(client,"teacher")
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE users SET active=0 WHERE email=?",(disabled["email"],))
    body={"title":"通知","body":"課程系統更新"}
    assert client.post("/admin/announcements",headers=headers(teacher),json=body).status_code==403
    result=client.post("/admin/announcements",headers=headers(admin),json=body)
    assert result.status_code==201 and result.json()["recipients"]==1
    assert client.get("/notifications",headers=headers(student)).json()["unread"]==1
    assert client.get("/notifications",headers=headers(teacher)).json()["items"]==[]
    assert client.post("/notifications/read-all",headers=headers(student)).json()["read"]==1
    assert client.post("/notifications/read-all",headers=headers(student)).json()["read"]==0
