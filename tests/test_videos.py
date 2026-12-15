from test_courses import create
from test_session import account, headers


def test_chunked_upload_and_partial_batch(client):
    _, teacher = account(client, "teacher")
    _, outsider = account(client, "teacher")
    course = create(client, teacher, status="published")
    root = f"/courses/{course}"
    auth = headers(teacher)
    content = b"\x00\x00\x00\x18ftypmp42" + b"sample-video-data"
    start = client.post(root+"/uploads", headers=auth, json={"filename":"lesson.mp4","size":len(content)})
    assert start.status_code == 201
    upload_id = start.json()["id"]
    path = root+f"/uploads/{upload_id}/chunks"
    assert client.put(path+"?offset=0", headers=headers(outsider), content=content).status_code == 404
    assert client.put(path+"?offset=1", headers=auth, content=content[:8]).status_code == 409
    assert client.put(path+"?offset=0", headers=auth, content=content[:8]).json()["received"] == 8
    assert client.put(path+"?offset=8", headers=auth, content=content[8:]).json()["complete"]
    batch = client.post(root+"/video-batches", headers=auth, json={"items":[
        {"title":"SQL","upload_id":upload_id,"authorized":True},
        {"title":"Bad link","youtube_url":"https://example.test/not-youtube","authorized":True},
        {"title":"YouTube","youtube_url":"https://youtu.be/abcdefghijk","authorized":True},
        {"title":"Duplicate","youtube_url":"https://www.youtube.com/watch?v=abcdefghijk","authorized":True},
    ]})
    assert batch.status_code == 201, batch.text
    items = batch.json()["items"]
    assert [x["status"] for x in items] == ["queued","failed","queued","failed"]
    assert items[3]["error"] == "duplicate_video"
    assert client.get(root+f"/video-batches/{batch.json()['id']}", headers=headers(outsider)).status_code == 404
    assert len(client.get(root+"/videos", headers=auth).json()["items"]) == 2
    assert client.get(root+f"/videos/{items[0]['video_id']}/media", headers=auth).content == content


def test_upload_validation_and_course_isolation(client):
    _, teacher = account(client, "teacher")
    body, student = account(client)
    course = create(client, teacher, status="published")
    root = f"/courses/{course}"
    auth = headers(teacher)
    assert client.post(root+"/uploads", headers=auth, json={"filename":"malware.exe","size":5}).status_code == 422
    started = client.post(root+"/uploads", headers=auth, json={"filename":"fake.mp4","size":4}).json()
    assert client.put(root+f"/uploads/{started['id']}/chunks?offset=0", headers=auth, content=b"evil").status_code == 422
    assert client.get(root+f"/uploads/{started['id']}",headers=auth).json()["received"] == 0
    assert client.get(root+"/videos",headers=headers(student)).status_code == 404
    client.post(root+"/enrollments",headers=auth,json={"email":body["email"]})
    batch = client.post(root+"/video-batches",headers=auth,json={"items":[{"title":"Queued","youtube_url":"https://youtu.be/abcdefghijk","authorized":True}]}).json()
    assert client.get(root+"/videos",headers=headers(student)).json()["items"] == []
    assert client.get(root+f"/videos/{batch['items'][0]['video_id']}",headers=headers(student)).status_code == 404


def test_batch_history_pagination_and_partial_status(client):
    _, teacher = account(client, "teacher")
    _, other = account(client, "teacher")
    _, student = account(client)
    course = create(client, teacher, status="published")
    other_course = create(client, other, status="published")
    root = f"/courses/{course}/video-batches"
    auth = headers(teacher)
    for i in range(3):
        response = client.post(root, headers=auth, json={"items":[
            {"title":f"failed {i}","upload_id":"failed-upload","authorized":True},
            {"title":f"video {i}","youtube_url":f"https://youtu.be/abcdefghij{i}","authorized":True}]})
        assert response.status_code == 201
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE videos SET status='completed'")
    first = client.get(root+"?limit=2", headers=auth).json()
    assert len(first["items"]) == 2
    assert all(row["status"] == "partial" and row["item_count"] == 2 for row in first["items"])
    next_page = client.get(root+f"?limit=2&before={first['next_cursor']}", headers=auth).json()
    assert len(next_page["items"]) == 1 and next_page["next_cursor"] is None
    assert next_page["items"][0]["id"] < first["items"][1]["id"]
    assert client.get(root,headers=headers(other)).status_code == 404
    assert client.get(root,headers=headers(student)).status_code == 403
    assert client.get(f"/courses/{other_course}/video-batches",headers=headers(other)).json()["items"] == []
