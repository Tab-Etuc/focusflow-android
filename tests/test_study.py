"""Regression tests for course-grounded study materials and privacy."""
from test_qa import ask, conversation, prepare
from test_session import account, headers


def setup_study(client):
    ai, teacher, student, course = prepare(client)
    conv = conversation(client, student, course)
    message = ask(client, student, course, conv).json()
    assert message["status"] == "answered"
    return ai, teacher, student, course, conv, message


def test_study_modes_cache_review_and_course_boundary(client):
    ai, teacher, student, course, conv, message = setup_study(client)
    source = message["citations"][0]
    endpoint = f"/courses/{course}/conversations/{conv}/messages/{message['id']}/study/"
    calls = []

    def model(system, payload, name, schema, **kwargs):
        calls.append(name)
        assert all(item["id"] == source["id"] for item in payload["evidence"])
        if name in ("study_review", "script_grounding"):
            return {"supported": True}
        if name == "study_visual":
            return {
                "kind": "sql_join", "title": "LEFT JOIN", "overview": "左表全部保留。",
                "frames": [], "quiz": {"question": "保留哪張表？", "options": ["左表", "右表", "都不保留"],
                "correct_index": 0, "explanation": "左表全部保留。"},
            }
        if name == "short_script":
            return {"title": "LEFT JOIN", "hook": "左表保留",
                    "scenes": [{"narration": "LEFT JOIN 保留左表。", "visual": "左表資料列",
                                "cited_ids": [source["id"]]}]}
        return {"text": "左表全部保留。", "cited_ids": [source["id"]]}

    ai.structured = model
    for mode in ("plain", "exam", "example", "visual", "short"):
        response = client.post(endpoint + mode, headers=headers(student))
        assert response.status_code == 200, response.text
        assert response.json()["citations"] == message["citations"]
        before = len(calls)
        assert client.post(endpoint + mode, headers=headers(student)).json() == response.json()
        assert len(calls) == before
    assert calls.count("study_review") == 4
    assert calls.count("script_grounding") == 1
    _, other = account(client)
    assert client.post(endpoint + "plain", headers=headers(other)).status_code == 404
    assert client.post(endpoint + "plain", headers=headers(teacher)).status_code == 403
    assert client.post(endpoint + "plain").status_code == 401
    assert client.delete(f"/courses/{course}/videos/{source['video_id']}/attach", headers=headers(teacher)).status_code == 204
    assert client.post(endpoint + "plain", headers=headers(student)).status_code == 409


def test_study_rejects_invalid_citations_and_review_failure(client):
    ai, teacher, student, course, conv, message = setup_study(client)
    source = message["citations"][0]
    endpoint = f"/courses/{course}/conversations/{conv}/messages/{message['id']}/study/plain"
    calls = []

    def invalid(system, payload, name, schema, **kwargs):
        calls.append(name)
        return {"text": "無效來源", "cited_ids": [source["id"] + 999]}

    ai.structured = invalid
    assert client.post(endpoint, headers=headers(student)).status_code == 503
    assert calls == ["study_explanation", "study_explanation"]

    def unsupported(system, payload, name, schema, **kwargs):
        if name == "study_review":
            return {"supported": False}
        return {"text": "無法支持", "cited_ids": [source["id"]]}

    ai.structured = unsupported
    assert client.post(endpoint, headers=headers(student)).status_code == 503
    with client.app.state.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM study_materials").fetchone()[0] == 0


def test_guide_and_private_review_context(client):
    ai, teacher, student, course, conv, message = setup_study(client)
    source = message["citations"][0]
    path = f"/courses/{course}/videos/{source['video_id']}"
    calls = []

    def model(system, payload, name, schema, **kwargs):
        calls.append(name)
        if name == "study_review":
            return {"supported": True}
        return {"chapters": [{"title": "LEFT JOIN", "takeaway": "左表全部保留。",
                               "cited_ids": [source["id"]]}]}

    ai.structured = model
    result = client.post(path + "/study-guide", headers=headers(student))
    assert result.status_code == 200, result.text
    assert result.json()["content"]["chapters"][0]["cited_ids"] == [source["id"]]
    assert client.post(path + "/study-guide", headers=headers(student)).json() == result.json()
    assert calls == ["study_guide", "study_review"]
    context = client.get(path + "/review-context", headers=headers(student)).json()
    assert context["hotspots"] == []
    assert context["personal"] == message["citations"]
    body, other = account(client)
    assert client.get(path + "/review-context", headers=headers(other)).status_code == 404
    assert client.post(f"/courses/{course}/enrollments", headers=headers(teacher),
                       json={"email": body["email"]}).status_code == 200
    context = client.get(path + "/review-context", headers=headers(other)).json()
    assert context["personal"] == []
    # Repeated interest is aggregated from actual questions, never individual text.
    with client.app.state.db.transaction() as conn:
        actor = conn.execute("SELECT id FROM users WHERE email=?", (body["email"],)).fetchone()[0]
        first = conn.execute("SELECT * FROM messages WHERE id=?", (message["id"],)).fetchone()
        new_conv = conn.execute("INSERT INTO conversations(user_id,course_id,created_at) VALUES(?,?,?)",
                               (actor, course, first["created_at"])).lastrowid
        conn.execute("""INSERT INTO messages(conversation_id,request_id,question,status,answer,citation_ids,revision,created_at,updated_at)
                      VALUES(?,?,?,'answered',?,?,?,?,?)""",
                     (new_conv, "other-request", "個人問題不可公開", first["answer"], first["citation_ids"],
                      first["revision"], first["created_at"], first["updated_at"]))
    context = client.get(path + "/review-context", headers=headers(student)).json()
    assert context["hotspots"][0]["learners"] == 2
    assert context["hotspots"][0]["questions"] == 2
    assert "個人問題不可公開" not in str(context)
