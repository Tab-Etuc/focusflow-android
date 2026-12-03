from test_qa import prepare
from test_session import account, headers


def test_quiz_grading_scope_and_cache(client):
    ai,teacher,student,course=prepare(client)
    root=f"/courses/{course}"
    video=client.get(root+"/videos",headers=headers(student)).json()["items"][0]["id"]
    path=root+f"/videos/{video}/quiz"
    calls=[]
    def generate(system,payload,schema_name,schema):
        calls.append(1)
        return {"questions":[{"question":f"Question {i}","options":["Left","Right","Both","Neither"],
                             "correct_index":0,"explanation":"LEFT JOIN keeps the left table.",
                             "cited_ids":[payload["evidence"][0]["id"]]} for i in range(3)]}
    ai.structured=generate
    auth=headers(student)
    quiz=client.post(path,headers=auth)
    assert quiz.status_code==200,quiz.text
    data=quiz.json()
    assert "correct_index" not in quiz.text and len(data["questions"])==3
    assert client.post(path,headers=auth).json()==data
    assert len(calls)==1
    grade=path+f"/{data['id']}/grade"
    assert client.post(grade,headers=auth,json={"answers":[0,1,0]}).json()["score"]==2
    assert client.post(grade,headers=auth,json={"answers":[4,1,0]}).status_code==422
    _,outsider=account(client)
    assert client.post(path,headers=headers(outsider)).status_code==404
    assert client.post(grade,headers=headers(outsider),json={"answers":[0,0,0]}).status_code==404
    client.delete(root+f"/videos/{video}/attach",headers=headers(teacher))
    assert client.post(grade,headers=auth,json={"answers":[0,0,0]}).status_code==404


def test_quiz_invalid_citations(client):
    ai,teacher,student,course=prepare(client)
    root=f"/courses/{course}"
    video=client.get(root+"/videos",headers=headers(student)).json()["items"][0]["id"]
    def generate(*args):
        return {"questions":[{"question":f"Question {i}","options":["Left","Right","Both","Neither"],
                              "correct_index":0,"explanation":"fake","cited_ids":[999999]} for i in range(3)]}
    ai.structured=generate
    assert client.post(root+f"/videos/{video}/quiz",headers=headers(student)).status_code==503
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT status FROM quizzes").fetchone()[0]=="failed"



def test_quiz_provider_timeout_does_not_retry_and_can_recover(client):
    from backend.ai import ProviderError
    ai,teacher,student,course=prepare(client)
    root=f"/courses/{course}"
    video=client.get(root+"/videos",headers=headers(student)).json()["items"][0]["id"]
    calls=[]
    def failing(*args):
        calls.append(1)
        raise ProviderError("provider_timeout")
    ai.structured=failing
    path=root+f"/videos/{video}/quiz"
    response=client.post(path,headers=headers(student))
    assert response.status_code==503 and response.json()["detail"]["code"]=="provider_timeout"
    assert len(calls)==1
    def good(system,payload,schema_name,schema):
        return {"questions":[{"question":f"Question {i}","options":["Left","Right","Both","Neither"],
                             "correct_index":0,"explanation":"LEFT JOIN keeps the left table.",
                             "cited_ids":[payload["evidence"][0]["id"]]} for i in range(3)]}
    ai.structured=good
    assert client.post(path,headers=headers(student)).status_code==200
