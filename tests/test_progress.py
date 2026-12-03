from test_qa import prepare
from test_session import account, headers


def test_real_watch_ranges_do_not_count_seek_or_duplicates(client):
    _,teacher,student,course=prepare(client)
    root=f"/courses/{course}"
    video=client.get(root+"/videos",headers=headers(student)).json()["items"][0]["id"]
    path=root+f"/videos/{video}"
    auth=headers(student)
    assert client.post(path+"/opened",headers=auth).status_code==200
    assert client.post(path+"/progress",headers=auth,json={"start_ms":1500,"end_ms":2000}).json()["percent"]==25
    assert not client.post(path+"/progress",headers=auth,json={"start_ms":1500,"end_ms":2000}).json()["completed"]
    result=client.post(path+"/progress",headers=auth,json={"start_ms":0,"end_ms":1200}).json()
    assert result["completed"] and result["watched_ms"]==1700
    assert client.post(path+"/progress",headers=auth,json={"start_ms":0,"end_ms":2000}).json()["watched_ms"]==2000
    assert client.get(root+"/progress",headers=auth).json()["completed"]==1
    assert client.get(path+"/transcript",headers=auth).json()["items"][0]["start_ms"]==0
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM audit WHERE action LIKE 'video_completed:%'").fetchone()[0]==1
    _,outsider=account(client)
    assert client.post(path+"/progress",headers=headers(outsider),json={"start_ms":0,"end_ms":1000}).status_code==404
    assert client.get(path+"/transcript",headers=headers(outsider)).status_code==404
    assert client.post(path+"/progress",headers=auth,json={"start_ms":2001,"end_ms":2200}).status_code==422
