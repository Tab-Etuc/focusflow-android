import json
import time

import httpx
import pytest

from backend.ai import AI, ProviderError
from backend.answer_stream import answer_preview
from backend.config import Settings
from test_qa import prepare, conversation
from test_session import account, headers


@pytest.mark.parametrize(("raw","expected"), [
    ('{"status":"answered","answer":"左表', "左表"),
    ('{"status":"partial","answer":"A\\nB\\u4', "A\nB"),
    ('{"status":"answered","answer":"A\\ud83d', "A"),
    ('{"status":"answered","answer":"A\\ud83d\\ude00', "A😀"),
    ('{"status":"refused","answer":"untrusted answer"', ""),
    ('{"answer":"no status yet', ""),
    ('{"note":{"status":"answered","answer":"nested"}}', ""),
    ('{"answer":"左表","status":"answered"}', "左表"),
])
def test_answer_preview(raw, expected):
    assert answer_preview(raw) == expected


def test_actual_provider_sse(tmp_path):
    def response(request):
        assert json.loads(request.content)["stream"] is True
        chunks=['{"status":"answered","answer":"','左','表','","cited_ids":[1]}']
        events=[{"choices":[{"delta":{"content":chunk},"finish_reason":None}]} for chunk in chunks]
        events.append({"choices":[{"delta":{},"finish_reason":"stop"}]})
        return httpx.Response(200,headers={"content-type":"text/event-stream"},
                              text="".join("data: "+json.dumps(event)+"\n\n" for event in events)+"data: [DONE]\n\n")
    ai=AI(Settings(tmp_path,llm_url="https://example.test/v1",llm_model="chat"),httpx.MockTransport(response))
    try:
        previews=[]
        result=ai.structured_stream("test",{},"test",{},lambda raw:previews.append(answer_preview(raw)))
        assert "左" in previews
        assert result=={"status":"answered","answer":"左表","cited_ids":[1]}
    finally:
        ai.close()


def test_stream_rejects_truncated_provider(tmp_path):
    ai=AI(Settings(tmp_path,llm_url="https://example.test/v1",llm_model="chat"),
          httpx.MockTransport(lambda _:httpx.Response(200,headers={"content-type":"text/event-stream"},
              text='data: {"choices":[{"delta":{"content":"{}"},"finish_reason":"length"}]}\n\n')))
    try:
        with pytest.raises(ProviderError,match="invalid_llm_response"):
            ai.structured_stream("test",{},"test",{},lambda _:None)
    finally:
        ai.close()


def read_events(client,path,student,request_id="stream-test-id"):
    with client.stream("POST",path,headers=headers(student),
                       json={"question":"LEFT JOIN 保留哪張表？","request_id":request_id}) as response:
        assert response.status_code==200
        assert response.headers["cache-control"]=="no-store"
        return [json.loads(line) for line in response.iter_lines()]


def test_stream_persists_final_and_reuses_idempotency(client):
    ai,teacher,student,course=prepare(client)
    conv=conversation(client,student,course)
    path=f"/courses/{course}/conversations/{conv}/messages/stream"
    def generate(system,payload,schema_name,schema,callback):
        result=ai.structured(system,payload,schema_name,schema)
        callback('{"status":"answered","answer":"LEFT JOIN')
        time.sleep(.15)
        callback(json.dumps(result,ensure_ascii=False))
        time.sleep(.15)
        return result
    ai.structured_stream=generate
    events=read_events(client,path,student)
    assert events[0]["type"]=="progress"
    assert any(event["type"]=="preview" and event["answer"]=="LEFT JOIN" for event in events)
    result=events[-1]["message"]
    assert result["status"]=="answered" and result["citations"]
    assert ai.generation_calls==1
    assert read_events(client,path,student)==[{"type":"final","message":result}]
    assert ai.generation_calls==1
    _, outsider=account(client)
    assert client.post(path,headers=headers(outsider),json={"question":"test"}).status_code==404


def test_stream_invalid_final_is_not_persisted_as_answer(client):
    ai,teacher,student,course=prepare(client)
    conv=conversation(client,student,course)
    path=f"/courses/{course}/conversations/{conv}/messages/stream"
    def generate(system,payload,schema_name,schema,callback):
        ai.mode="invalid"
        output=ai.structured(system,payload,schema_name,schema)
        callback(json.dumps(output,ensure_ascii=False))
        time.sleep(.1)
        return output
    ai.structured_stream=generate
    result=read_events(client,path,student)[-1]["message"]
    assert result["status"]=="failed" and result["answer"] is None
    assert result["citations"]==[] and result["error"]=="invalid_answer_citations"
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM faq_cache").fetchone()[0]==0


def test_stream_rechecks_revoked_session(client):
    ai,teacher,student,course=prepare(client)
    conv=conversation(client,student,course)
    path=f"/courses/{course}/conversations/{conv}/messages/stream"
    def generate(system,payload,schema_name,schema,callback):
        output=ai.structured(system,payload,schema_name,schema)
        with client.app.state.db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE user_id=(SELECT user_id FROM conversations WHERE id=?)",(conv,))
        callback(json.dumps(output,ensure_ascii=False))
        time.sleep(.15)
        return output
    ai.structured_stream=generate
    events=read_events(client,path,student)
    assert not any(event["type"]=="preview" for event in events)
    assert events[-1]=={"type":"error","status":401,"code":"session_invalid"}


def test_stream_unsupported_provider_falls_back(tmp_path):
    calls=[]
    def response(request):
        data=json.loads(request.content)
        calls.append(data.get("stream",False))
        if data.get("stream"):
            return httpx.Response(400)
        return httpx.Response(200,json={"choices":[{"message":{"content":"{\"answer\":\"左表\"}"},"finish_reason":"stop"}]})
    ai=AI(Settings(tmp_path,llm_url="https://example.test/v1",llm_model="chat"),httpx.MockTransport(response))
    try:
        assert ai.structured_stream("test",{},"test",{},lambda _:pytest.fail("Unexpected preview"))=={"answer":"左表"}
        assert calls==[True,False]
    finally:
        ai.close()
