from test_qa import prepare
from test_session import account, headers


def question():
    return {"topic": "LEFT JOIN", "question": "LEFT JOIN 有什麼用途？", "board": None}


def report():
    return {"feedback": "謝謝老師！", "question": None, "board": None,
            "report": {"scores": {"correctness": 75, "completeness": 80, "clarity": 85, "reasoning": 70},
                       "strengths": ["理解左表保留"], "gaps": ["補充反例"], "next_step": "比較 ON 與 WHERE"}}


def test_reverse_dialogue_and_permissions(client):
    ai, teacher, student, course = prepare(client)
    body, other = account(client)
    root = f"/courses/{course}/reverse-classroom"
    auth = headers(student)
    video = client.get(f"/courses/{course}/videos", headers=auth).json()["items"][0]["id"]
    seen = []

    def structured(system, payload, name, schema, **kwargs):
        assert payload["evidence"]
        assert "左表" in payload["evidence"][0]["text"]
        if name == "reverse_question":
            assert payload["topic"] == "LEFT JOIN"
            return question()
        assert name == "reverse_followup"
        rounds = payload["rounds"]
        seen.append(rounds)
        if payload["must_finish"]:
            assert len(rounds) == 5
            return report()
        return {"feedback": "我想確認一下", "question": f"第 {len(rounds)} 個反例怎麼解釋？",
                "board": {"kind": "sql_join", "title": "比較", "nodes": ["學生", "課程"]}, "report": None}

    ai.structured = structured
    data = {"topic": "LEFT JOIN", "video_id": video}
    assert client.post(root, json=data).status_code == 401
    assert client.post(root, headers=headers(teacher), json=data).status_code == 403
    assert client.post(root, headers=headers(other), json=data).status_code == 404
    assert client.post(root, headers=auth, json={**data, "video_id": video + 10000}).status_code == 404
    created = client.post(root, headers=auth, json=data)
    assert created.status_code == 201, created.text
    session = created.json()
    assert session["grounded"] is True and session["rounds"] == []
    turn = root + "/" + session["id"] + "/turn"
    assert client.post(f"/courses/{course}/enrollments", headers=headers(teacher), json={"email": body["email"]}).status_code == 200
    assert client.post(turn, headers=headers(other), json={"version": 0, "answer": "test"}).status_code == 404
    assert client.post(turn, headers=auth, json={"version": 0, "finish": True}).status_code == 422
    for i in range(5):
        answer = f"第{i}輪：左表全部保留，沒有配對是NULL"
        response = client.post(turn, headers=auth, json={"version": i, "answer": answer})
        assert response.status_code == 200, response.text
        session = response.json()
        assert session["version"] == i + 1
        assert session["rounds"][-1]["answer"] == answer
        assert seen[-1] == session["rounds"]
        assert client.post(turn, headers=auth, json={"version": i, "answer": "重複"}).status_code == 409
    assert session["report"] == report()["report"] and session["question"] is None
    assert client.post(turn, headers=auth, json={"version": 5, "answer": "結束了"}).status_code == 409


def test_reverse_retries_invalid_response_and_early_finish(client):
    ai, teacher, student, course = prepare(client)
    auth = headers(student)
    root = f"/courses/{course}/reverse-classroom"
    ai.structured = lambda *a, **kw: question()
    result = client.post(root, headers=auth, json={"topic": "LEFT JOIN"})
    assert result.status_code == 201, result.text
    turn = root + "/" + result.json()["id"] + "/turn"
    calls = []
    def invalid(*args, **kwargs):
        calls.append(1)
        return report()
    ai.structured = invalid
    assert client.post(turn, headers=auth, json={"version": 0, "answer": "左表"}).status_code == 503
    assert len(calls) == 2
    result = client.post(turn, headers=auth, json={"version": 0, "answer": "左表", "finish": True})
    assert result.status_code == 200, result.text
    assert result.json()["rounds"] == [{"question": question()["question"], "answer": "左表"}]
    assert result.json()["report"] is not None
    ai.structured = lambda *a, **kw: question()
    result = client.post(root, headers=auth, json={})
    turn = root + "/" + result.json()["id"] + "/turn"
    with client.app.state.db.transaction() as conn:
        conn.execute("UPDATE courses SET revision=revision+1 WHERE id=?", (course,))
    assert client.post(turn, headers=auth, json={"version": 0, "answer": "左表"}).status_code == 409
