from test_session import account, headers


def create(client, credential, name="Database", status="draft"):
    result = client.post("/courses", headers=headers(credential), json={"name": name, "status": status})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def test_course_crud_and_ownership(client):
    _, teacher = account(client, "teacher")
    _, outsider = account(client, "teacher")
    _, student = account(client)
    _, admin = account(client, "admin")
    course_id = create(client, teacher)
    path = f"/courses/{course_id}"
    assert client.get(path, headers=headers(teacher)).status_code == 200
    assert client.get(path, headers=headers(outsider)).status_code == 404
    assert client.get(path, headers=headers(student)).status_code == 404
    assert client.get(path, headers=headers(admin)).status_code == 200
    update = {"name": "SQL", "description": "Relational database", "status": "published"}
    assert client.put(path, headers=headers(outsider), json=update).status_code == 404
    assert client.put(path, headers=headers(teacher), json=update).json()["revision"] == 2
    assert client.post("/courses", headers=headers(student), json=update).status_code == 403
    assert client.get("/courses", headers=headers(student)).json()["items"] == []
    assert client.delete(path, headers=headers(admin)).status_code == 204
    assert client.get(path, headers=headers(teacher)).status_code == 404


def test_course_pagination_and_input(client):
    _, teacher = account(client, "teacher")
    first = create(client, teacher, "A")
    second = create(client, teacher, "B")
    page = client.get("/courses?limit=1", headers=headers(teacher)).json()
    assert [row["id"] for row in page["items"]] == [first]
    assert page["next_cursor"] == first
    tail = client.get(f"/courses?after={first}&limit=1", headers=headers(teacher)).json()
    assert [row["id"] for row in tail["items"]] == [second]
    assert tail["next_cursor"] is None
    assert client.post("/courses", headers=headers(teacher), json={"name": " "}).status_code == 422
    assert client.get("/courses").status_code == 401
