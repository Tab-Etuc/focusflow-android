import time

from test_short_assets import approved, new_asset
from test_session import account, headers


def test_media_grant_path_session_expiry_and_course_scope(client):
    teacher, student, course, root, script, _ = approved(client)
    asset = new_asset(client, teacher, root, script)
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE short_assets SET status='uploaded' WHERE id=?", (int(asset.split('/')[-1]),))
    path = asset + "/media"
    assert client.get(path).status_code == 401
    assert client.post("/web-media", json={"path": path}).status_code == 401
    assert client.post("/web-media", headers=headers(teacher), json={"path": "/admin/users"}).status_code == 422
    _, outsider = account(client)
    assert client.post("/web-media", headers=headers(outsider), json={"path": path}).status_code == 404
    grant = client.post("/web-media", headers=headers(teacher), json={"path": path}).json()
    assert client.get(grant["url"]).status_code == 200
    assert client.get(grant["url"], headers={"Range": "bytes=0-7"}).status_code == 206
    assert client.get(root + "/videos/1/media?" + grant["url"].split("?")[1]).status_code == 401
    assert client.get("/auth/me?" + grant["url"].split("?")[1]).status_code == 401
    student_grant = client.post("/web-media", headers=headers(student), json={"path":path}).json()
    assert client.get(student_grant["url"]).status_code == 404
    published = client.post(asset + "/review", headers=headers(teacher), json={"version":1,"decision":"approve"})
    assert published.status_code == 200
    assert client.get(student_grant["url"]).status_code == 200
    client.delete(root + "/enrollments/" + str(client.get("/auth/me",headers=headers(student)).json()["id"]),headers=headers(teacher)).raise_for_status()
    assert client.get(student_grant["url"]).status_code == 404
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE web_media_grants SET expires=?", (int(time.time())-1,))
    assert client.get(grant["url"]).status_code == 401
    grant = client.post("/web-media", headers=headers(teacher), json={"path":path}).json()
    client.post("/auth/logout", headers=headers(teacher)).raise_for_status()
    assert client.get(grant["url"]).status_code == 401


def test_capacitor_cors_and_web_path(client):
    headers_ = {"Origin":"https://localhost","Access-Control-Request-Method":"POST",
                "Access-Control-Request-Headers":"authorization,content-type"}
    response = client.options("/web-media",headers=headers_)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"]=="https://localhost"
    response = client.options("/web-media",headers={**headers_,"Origin":"https://other.example"})
    assert response.status_code == 400
    assert client.get("/app",follow_redirects=False).headers["location"]=="/app/"
    assert client.get("/app/%2e%2e/backend/auth.py").status_code == 404
