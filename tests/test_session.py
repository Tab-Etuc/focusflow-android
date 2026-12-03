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
