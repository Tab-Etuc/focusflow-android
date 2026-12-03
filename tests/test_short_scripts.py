from test_qa import prepare, conversation, ask
from test_session import account, headers


def setup_script(client):
    ai, teacher, student, course = prepare(client)
    conv = conversation(client, student, course)
    ask(client, student, course, conv)
    root=f"/courses/{course}"
    topic=client.get(root+"/short-topics",headers=headers(teacher)).json()["items"][0]["topic"]
    def generate(system,payload,schema_name,schema):
        if schema_name == "script_grounding":
            return {"supported":True}
        return {"title":"SQL","hook":"JOIN 如何運作？","scenes":[{"narration":"LEFT JOIN 保留左表","visual":"左表","cited_ids":[payload["evidence"][0]["id"]]}]}
    ai.structured=generate
    return ai, teacher, student, course, root, topic


def test_script_evidence_version_and_permission(client,monkeypatch):
    ai,teacher,student,course,root,topic=setup_script(client)
    _,other=account(client,"teacher")
    assert client.get(root+"/short-topics",headers=headers(other)).status_code==404
    assert client.get(root+"/short-topics",headers=headers(student)).status_code==403
    assert client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":"unknown"}).status_code==422
    response=client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":topic})
    assert response.status_code==201,response.text
    script=response.json()
    assert script["versions"][0]["content"]["scenes"][0]["cited_ids"]==[script["versions"][0]["evidence"][0]["id"]]
    url=root+f"/short-scripts/{script['id']}/review"
    revised=client.post(url,headers=headers(teacher),json={"version":1,"action":"revise","feedback":"簡潔一些"}).json()
    assert revised["current_version"]==2
    assert revised["versions"][0]["evidence"]==revised["versions"][1]["evidence"]
    assert client.post(url,headers=headers(teacher),json={"version":1,"action":"approve"}).status_code==409
    assert client.post(url,headers=headers(teacher),json={"version":2,"action":"approve"}).json()["status"]=="approved"
    monkeypatch.setenv("FOCUSFLOW_SHORTS_ENABLED","0")
    assert client.get(root+"/short-topics",headers=headers(teacher)).status_code==404


def test_invalid_script_citations(client):
    ai,teacher,student,course,root,topic=setup_script(client)
    calls=[]
    def generate(*args):
        calls.append(1)
        return {"title":"SQL","hook":"JOIN","scenes":[{"narration":"錯誤","visual":"圖","cited_ids":[99999]}]}
    ai.structured=generate
    response=client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":topic})
    assert response.status_code==503
    assert len(calls)==2
    assert client.get(root+"/short-scripts",headers=headers(teacher)).json()["items"]==[]


def test_valid_ids_but_unsupported_script_is_rejected(client):
    ai,teacher,student,course,root,topic=setup_script(client)
    original=ai.structured
    verdicts=[]
    def generate(system,payload,schema_name,schema):
        if schema_name=="script_grounding":
            verdicts.append(1)
            return {"supported":False}
        return original(system,payload,schema_name,schema)
    ai.structured=generate
    response=client.post(root+"/short-scripts",headers=headers(teacher),json={"topic":topic})
    assert response.status_code==503
    assert len(verdicts)==2
    assert client.get(root+"/short-scripts",headers=headers(teacher)).json()["items"]==[]
