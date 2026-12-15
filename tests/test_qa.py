import time
from types import SimpleNamespace

import numpy as np

from backend.ai import ProviderError
from backend.qa import Question, _begin, run_message
from backend.worker import process_one, Transcriber
from test_courses import create
from test_processing import create_video, caption
from test_session import account, headers


class FakeAI:
    settings=SimpleNamespace(embedding_model="test-embed",llm_model="test-chat")
    configured={"llm":True,"embedding":True}

    def __init__(self):
        self.embedding_calls=0
        self.generation_calls=0
        self.mode="answer"
        self.last_payload=None

    def embed(self,texts):
        self.embedding_calls+=1
        return np.array([[1.,0.] for _ in texts],dtype=np.float32)

    def structured(self,system,payload,schema_name,schema):
        self.generation_calls+=1
        self.last_payload=payload
        if self.mode=="error":
            raise ProviderError("provider_timeout")
        if self.mode in {"general","general_with_fake_citation"}:
            return {"status":"general","answer":"RIGHT JOIN 保留右表所有資料列。",
                    "cited_ids":[payload["evidence"][0]["id"]] if self.mode=="general_with_fake_citation" else []}
        if self.mode=="refuse" or not payload["evidence"]:
            return {"status":"refused","answer":"unknown","cited_ids":[]}
        identifier=999999 if self.mode=="invalid" else payload["evidence"][0]["id"]
        return {"status":"answered","answer":"LEFT JOIN 保留左表。","cited_ids":[identifier]}


def prepare(client,with_video=True):
    _,teacher=account(client,"teacher")
    body,student=account(client)
    course=create(client,teacher,status="published")
    root=f"/courses/{course}"
    assert client.post(root+"/enrollments",headers=headers(teacher),json={"email":body["email"]}).status_code==200
    ai=FakeAI()
    client.app.state.ai=ai
    if with_video:
        video=create_video(client,course,teacher,youtube_url="https://youtu.be/abcdefghijk")
        assert caption(client,course,video,teacher).status_code==200
        assert process_one(client.app.state.db,client.app.state.settings,ai,Transcriber())
    return ai,teacher,student,course


def conversation(client,student,course):
    response=client.post(f"/courses/{course}/conversations",headers=headers(student))
    assert response.status_code==201,response.text
    return response.json()["id"]


def ask(client,student,course,conversation_id,question="LEFT JOIN 保留哪張表？",request_id="request-12345"):
    return client.post(f"/courses/{course}/conversations/{conversation_id}/messages",headers=headers(student),
                       json={"question":question,"request_id":request_id})


def test_qa_citations_cache_and_isolation(client):
    ai,teacher,student,course=prepare(client)
    outsider_body,outsider=account(client)
    other=create(client,teacher,"private",status="published")
    other_video=create_video(client,other,teacher,youtube_url="https://youtu.be/zyxwvutsrqp")
    client.put(f"/courses/{other}/videos/{other_video}/captions",headers=headers(teacher),
               json={"content":"WEBVTT\n\n00:00:00.000 --> 00:00:01.500\n機密其他課程。\n","duration_ms":2000})
    process_one(client.app.state.db,client.app.state.settings,ai,Transcriber())
    conv=conversation(client,student,course)
    result=ask(client,student,course,conv).json()
    assert result["status"]=="answered",result
    assert len(result["citations"])==1
    assert result["citations"][0]["start_ms"]==0
    assert "左表" in result["citations"][0]["text"]
    assert all("機密" not in item["text"] for item in ai.last_payload["evidence"])
    assert ai.generation_calls==1
    assert ask(client,student,course,conv).json()["id"]==result["id"]
    assert ai.generation_calls==1
    second=conversation(client,student,course)
    assert ask(client,student,course,second).json()["status"]=="answered"
    assert ai.generation_calls==1
    assert ask(client,student,course,conv,"那如果沒有配對？","request-23456").json()["status"]=="answered"
    assert ai.generation_calls==2 and ai.last_payload["history"]
    assert ask(client,outsider,course,conv).status_code==404
    assert client.get(f"/courses/{course}/conversations/{conv}/messages",headers=headers(outsider)).status_code==404
    assert client.post(f"/courses/{other}/conversations",headers=headers(student)).status_code==404
    assert client.delete(f"/courses/{course}/faq",headers=headers(student)).status_code==403
    assert client.delete(f"/courses/{course}/faq",headers=headers(teacher)).json()["deleted"]==1


def test_qa_refusal_retry_and_quota(client):
    ai,teacher,student,course=prepare(client,with_video=False)
    conv=conversation(client,student,course)
    result=ask(client,student,course,conv).json()
    assert result["status"]=="refused" and result["citations"]==[]
    assert ai.generation_calls==1 and ai.embedding_calls==0
    video=create_video(client,course,teacher,youtube_url="https://youtu.be/abcdefghijk")
    assert caption(client,course,video,teacher).status_code==200
    assert process_one(client.app.state.db,client.app.state.settings,ai,Transcriber())
    ai.mode="invalid"
    failed=ask(client,student,course,conv,"JOIN 是什麼？","request-2").json()
    assert failed["status"]=="failed" and failed["error"]=="invalid_answer_citations"
    ai.mode="answer"
    retry=client.post(f"/courses/{course}/conversations/{conv}/messages/{failed['id']}/retry",headers=headers(student))
    assert retry.json()["status"]=="answered"
    assert retry.json()["attempt"]==2
    for n in range(3):
        result=ask(client,student,course,conv,f"問題 {n}","request-extra-"+str(n))
        assert result.status_code==200
    assert ask(client,student,course,conv,"再問一題","request-over-quota").status_code==429
    rows=client.get(f"/courses/{course}/conversations/{conv}/messages",headers=headers(student)).json()["items"]
    assert rows[0]["status"]=="stale"
    assert rows[0]["answer"] is None
    assert len(rows)==5


def test_qa_course_revision_invalidates_cache(client):
    ai,teacher,student,course=prepare(client)
    conv=conversation(client,student,course)
    first=ask(client,student,course,conv).json()
    assert first["status"]=="answered"
    video=first["citations"][0]["video_id"]
    assert client.delete(f"/courses/{course}/videos/{video}/attach",headers=headers(teacher)).status_code==204
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM faq_cache").fetchone()[0]==0
    second=conversation(client,student,course)
    result=ask(client,student,course,second).json()
    assert result["status"]=="refused"
    assert result["citations"]==[]



def test_retry_refuses_parallel_message_in_same_conversation(client):
    ai,teacher,student,course=prepare(client)
    conv=conversation(client,student,course)
    ai.mode="invalid"
    failed=ask(client,student,course,conv).json()
    assert failed["status"]=="failed"
    state=client.app.state
    with state.db.connect() as conn:
        actor=dict(conn.execute("SELECT id,name,email,role FROM users WHERE role='student'").fetchone())
    _begin(state.db,state.settings,actor,course,conv,Question(question="另一題",request_id="parallel-question"))
    response=client.post(f"/courses/{course}/conversations/{conv}/messages/{failed['id']}/retry",headers=headers(student))
    assert response.status_code==409 and response.json()["detail"]["code"]=="conversation_busy"

def test_history_newest_first_and_backward_keyset_pagination(client):
    _, teacher, student, course = prepare(client)
    auth = headers(student)
    root = f"/courses/{course}/conversations"
    ids = [conversation(client, student, course) for _ in range(4)]
    latest = client.get(root, params={"before": 0, "limit": 2}, headers=auth).json()
    assert [item["id"] for item in latest["items"]] == ids[2:][::-1]
    assert latest["next_cursor"] == ids[2]
    older = client.get(root, params={"before": latest["next_cursor"], "limit": 2}, headers=auth).json()
    assert [item["id"] for item in older["items"]] == ids[:2][::-1]
    assert older["next_cursor"] is None
    legacy = client.get(root, params={"after": ids[1]}, headers=auth).json()
    assert [item["id"] for item in legacy["items"]] == ids[2:]
    assert client.get(root, params={"after": ids[0], "before": ids[3]}, headers=auth).status_code == 422

    message_ids = [
        ask(client, student, course, ids[-1], f"LEFT JOIN 問題 {index}", f"history-page-{index}").json()["id"]
        for index in range(4)
    ]
    endpoint = f"{root}/{ids[-1]}/messages"
    latest = client.get(endpoint, params={"before": 0, "limit": 2}, headers=auth).json()
    assert [item["id"] for item in latest["items"]] == message_ids[2:][::-1]
    assert all(item["citations"] for item in latest["items"])
    older = client.get(endpoint, params={"before": latest["next_cursor"]}, headers=auth).json()
    assert [item["id"] for item in older["items"]] == message_ids[:2][::-1]
    assert older["next_cursor"] is None
    _, outsider = account(client)
    assert client.get(endpoint, params={"before": 0}, headers=headers(outsider)).status_code == 404


def test_pending_message_recovers_after_reconnect_and_timeout(client):
    ai, teacher, student, course = prepare(client)
    auth = headers(student)
    conv = conversation(client, student, course)
    state = client.app.state
    with state.db.connect() as conn:
        actor = dict(conn.execute("SELECT id,name,email,role FROM users WHERE role='student'").fetchone())
    body = Question(question="LEFT JOIN 保留哪張表？", request_id="reconnect-request")
    identifier, created = _begin(state.db, state.settings, actor, course, conv, body)
    assert created
    endpoint = f"/courses/{course}/conversations/{conv}/messages/{identifier}"
    assert client.get(endpoint, headers=auth).json()["status"] == "pending"
    _, outsider = account(client)
    assert client.get(endpoint, headers=headers(outsider)).status_code == 404
    result = run_message(state.db, ai, actor, course, conv, identifier)
    assert client.get(endpoint, headers=auth).json() == result
    assert result["status"] == "answered"

    second = Question(question="JOIN 如何處理空值？", request_id="expired-request")
    expired, created = _begin(state.db, state.settings, actor, course, conv, second)
    assert created
    with state.db.transaction() as conn:
        conn.execute("UPDATE messages SET updated_at=? WHERE id=?", (int(time.time())-301, expired))
    old_path = f"/courses/{course}/conversations/{conv}/messages/{expired}"
    assert client.get(old_path, headers=auth).json()["status"] == "failed"
    assert client.get(old_path, headers=auth).json()["error"] == "request_expired"
    assert ask(client, student, course, conv, second.question, second.request_id).json()["status"] == "failed"
    recovered = client.post(old_path+"/retry", headers=auth).json()
    assert recovered["status"] == "answered"
    assert recovered["attempt"] == 2
    with state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM question_usage").fetchone()[0] == 2


def test_general_answer_has_no_teaching_citations_or_faq_cache(client):
    ai, teacher, student, course = prepare(client)
    conv = conversation(client, student, course)
    assert ask(client, student, course, conv).json()["status"] == "answered"
    ai.mode = "general"
    followup = ask(client, student, course, conv, "那有 RIGHT JOIN 嗎？", "right-join-followup").json()
    assert followup["status"] == "general"
    assert followup["answer"].startswith("一般知識補充（未引用課程教材）")
    assert "右表" in followup["answer"]
    assert followup["citations"] == []
    assert ai.last_payload["history"][0]["status"] == "answered"
    root = f"/courses/{course}/conversations/{conv}/messages"
    restored = client.get(f"{root}/{followup['id']}", headers=headers(student)).json()
    assert restored == followup
    topics = client.get(f"/courses/{course}/short-topics", headers=headers(teacher)).json()["items"]
    assert [item["topic"] for item in topics] == ["LEFT JOIN 保留哪張表？"]
    ai.mode = "general_with_fake_citation"
    invalid = ask(client, student, course, conv, "有右外部連接嗎？", "invalid-general-citation").json()
    assert invalid["status"] == "failed" and invalid["error"] == "invalid_answer_citations"
    with client.app.state.db.snapshot() as conn:
        assert conn.execute("SELECT count(*) FROM faq_cache").fetchone()[0] == 1


def test_general_answer_without_indexed_material_skips_embedding(client):
    ai, _, student, course = prepare(client, with_video=False)
    ai.mode = "general"
    conv = conversation(client, student, course)
    result = ask(client, student, course, conv, "SQL 的 RIGHT JOIN 會保留哪張表？").json()
    assert result["status"] == "general" and result["citations"] == []
    assert ai.generation_calls == 1 and ai.embedding_calls == 0
    assert ai.last_payload["evidence"] == []
    assert ai.last_payload["course"]
