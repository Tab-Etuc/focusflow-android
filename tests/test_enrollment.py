import uuid

from test_courses import create
from test_session import account, headers


def test_enrollment_and_revocation(client):
    _, teacher = account(client, "teacher")
    _, outsider = account(client, "teacher")
    body, student = account(client)
    course = create(client, teacher)
    path = f"/courses/{course}/enrollments"
    assert client.post(path, headers=headers(student), json={"email": body["email"]}).status_code == 403
    assert client.post(path, headers=headers(outsider), json={"email": body["email"]}).status_code == 404
    result = client.post(path, headers=headers(teacher), json={"email": body["email"]})
    assert result.status_code == 200
    student_id = result.json()["user_id"]
    assert client.post(path, headers=headers(teacher), json={"email": body["email"]}).status_code == 200
    assert client.get(path, headers=headers(teacher)).json()["items"][0]["active"] == 1
    assert client.get(f"/courses/{course}", headers=headers(student)).status_code == 404
    assert client.put(f"/courses/{course}", headers=headers(teacher), json={"name":"DB", "status":"published"}).status_code == 200
    assert client.get(f"/courses/{course}", headers=headers(student)).status_code == 200
    assert len(client.get("/courses", headers=headers(student)).json()["items"]) == 1
    assert client.delete(f"{path}/{student_id}", headers=headers(teacher)).status_code == 200
    assert client.get(f"/courses/{course}", headers=headers(student)).status_code == 404
    assert client.get(path, headers=headers(teacher)).json()["items"][0]["active"] == 0
    assert client.post(path, headers=headers(teacher), json={"email": body["email"]}).status_code == 200
    assert client.get(f"/courses/{course}", headers=headers(student)).status_code == 200


def test_roster_invitation_and_partial_errors(client):
    _, teacher = account(client, "teacher")
    existing, _ = account(client)
    course = create(client, teacher, status="published")
    path = f"/courses/{course}/enrollments/import"
    csv = f"name,email,student_id\nNew,new@example.test,123\nRepeat,new@example.test,456\nBad,bad,1\nExisting,{existing['email']},999\n"
    response = client.post(path, headers=headers(teacher), files={"file": ("roster.csv", csv.encode(), "text/csv")})
    assert response.status_code == 200, response.text
    rows = response.json()["items"]
    assert [row["status"] for row in rows] == ["invited", "skipped", "skipped", "assigned"]
    phrase = uuid.uuid4().hex
    activation = {"code": rows[0]["activation_code"], "password": phrase}
    activated = client.post("/auth/activate", json=activation)
    assert activated.status_code == 200
    assert client.post("/auth/activate", json=activation).status_code == 400
    assert client.get(f"/courses/{course}", headers=headers(activated.json()["access_token"])).status_code == 200
    invalid = client.post(path, headers=headers(teacher), files={"file": ("bad.csv", b"wrong,header\nx,y\n", "text/csv")})
    assert invalid.status_code == 422
