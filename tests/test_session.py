import time
import uuid


def account(client, role="student"):
    phrase = uuid.uuid4().hex
    email = f"{uuid.uuid4().hex}@example.test"
    body = {"name": "Test user", "email": email, "password": phrase}
    created = client.post("/auth/register", json=body)
    assert created.status_code == 201
    if role != "student":
        with client.app.state.db.transaction() as conn:
            conn.execute("UPDATE users SET role=? WHERE email=?", (role, email))
    return {**body, "role": role}, created.json()["access_token"]


def login(client, body, admin=False):
    return client.post("/auth/admin/login" if admin else "/auth/login",
                       json={key: body[key] for key in ("email", "password", "role")})


def headers(credential):
    return {"Authorization": "Bearer " + credential}


def test_login_session_and_logout(client):
    body, initial = account(client)
    result = login(client, body)
    assert result.status_code == 200
    credential = result.json()["access_token"]
    assert credential != initial
    assert client.get("/auth/me", headers=headers(credential)).json()["email"] == body["email"]
    assert client.post("/auth/logout", headers=headers(credential)).status_code == 204
    assert client.get("/auth/me", headers=headers(credential)).status_code == 401


def test_role_and_disabled_account(client):
    body, initial = account(client, "teacher")
    assert login(client, body).status_code == 200
    assert login(client, {**body, "role": "student"}).status_code == 403
    assert login(client, body, admin=True).status_code == 403
    admin, _ = account(client, "admin")
    assert login(client, admin).status_code == 403
    assert login(client, admin, admin=True).status_code == 200
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE users SET active=0 WHERE email=?", (body["email"],))
    assert login(client, body).status_code == 403
    assert client.get("/auth/me", headers=headers(initial)).status_code == 401


def test_lockout_and_expired_window(client):
    body, _ = account(client)
    wrong = {**body, "password": uuid.uuid4().hex}
    for attempt in range(1, 6):
        response = login(client, wrong)
        assert response.status_code == (429 if attempt == 5 else 401)
        assert response.json()["detail"]["remaining"] == 5-attempt
    assert login(client, body).status_code == 429
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE login_failures SET locked_until=?", (int(time.time())-1,))
    assert login(client, body).status_code == 200
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM login_failures").fetchone()[0] == 0


def test_invalid_expired_session(client):
    _, initial = account(client)
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=headers(uuid.uuid4().hex)).status_code == 401
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE sessions SET expires=0")
    assert client.get("/auth/me", headers=headers(initial)).status_code == 401


def test_public_demo_has_normal_student_permissions(client, database):
    from backend.manage import create_demo_student

    _, teacher_token = account(client, "teacher")
    teacher = headers(teacher_token)
    published = client.post("/courses", headers=teacher, json={"name": "Demo", "status": "published"})
    private = client.post("/courses", headers=teacher, json={"name": "Private", "status": "published"})
    assert published.status_code == private.status_code == 201
    demo_course, other_course = published.json()["id"], private.json()["id"]

    assert client.post("/auth/demo-login").status_code == 404
    demo_id = create_demo_student(database, demo_course)
    assert create_demo_student(database, demo_course) == demo_id

    first = client.post("/auth/demo-login")
    second = client.post("/auth/demo-login")
    assert first.status_code == second.status_code == 200
    assert first.json()["user"] == second.json()["user"]
    assert first.json()["user"]["id"] == demo_id
    assert first.json()["user"]["role"] == "student"
    assert first.json()["access_token"] != second.json()["access_token"]
    assert first.json()["expires_at"] > int(time.time()) + 7200

    demo = headers(first.json()["access_token"])
    courses = client.get("/courses", headers=demo)
    assert [item["id"] for item in courses.json()["items"]] == [demo_course]
    assert client.get(f"/courses/{other_course}", headers=demo).status_code in (403, 404)
    edited = client.patch("/me/profile", headers=demo, json={"name": "Updated demo student"})
    assert edited.status_code == 200
    assert edited.json()["user"]["name"] == "Updated demo student"
    assert client.post(f"/courses/{demo_course}/conversations", headers=demo).status_code == 201
    assert client.post(f"/courses/{other_course}/conversations", headers=demo).status_code in (403, 404)
    assert client.get("/admin/users", headers=demo).status_code == 403

    grant = client.post("/web-media", headers=demo, json={"path": f"/courses/{demo_course}/videos/1/media"})
    assert grant.status_code == 200
    assert client.post("/auth/logout", headers=demo).status_code == 204
    assert client.get("/auth/me", headers=demo).status_code == 401
    assert client.get("/auth/me", headers=headers(second.json()["access_token"])).status_code == 200

    with database.transaction() as conn:
        conn.execute("UPDATE users SET role='teacher' WHERE id=?", (demo_id,))
    assert client.post("/auth/demo-login").status_code == 404
    assert client.get("/auth/me", headers=headers(second.json()["access_token"])).status_code == 401
