from dataclasses import replace

from test_session import account, headers


def diagram():
    return {
        "kind": "diagram", "title": "水循環", "overview": "水在不同環境中循環。",
        "frames": [{
            "title": f"階段 {i}", "explanation": "水在循環中移動。",
            "nodes": [
                {"id": "water", "label": "水", "detail": "水蒸發", "x": 15, "y": 50, "tone": "blue"},
                {"id": "cloud", "label": "雲", "detail": "水蒸氣凝結", "x": 85, "y": 50, "tone": "mint"},
            ],
            "edges": [{"source": "water", "target": "cloud"}],
        } for i in range(3)],
        "quiz": {"question": "凝結形成什麼？", "options": ["雲", "石頭", "沙"], "correct_index": 0, "explanation": "水蒸氣凝結形成雲。"},
    }


def test_lab_auth_quota_retry_and_validation(client):
    _, student = account(client)
    _, teacher = account(client, "teacher")
    endpoint = "/lab/generate"
    body = {"topic": "水循環"}
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, json=body, headers=headers(teacher)).status_code == 403
    assert client.post(endpoint, json=body, headers=headers(student)).status_code == 503
    ai = client.app.state.ai
    ai.settings = replace(ai.settings, llm_url="http://example.test", llm_model="test")
    client.app.state.settings = replace(client.app.state.settings, lab_daily_generations=2)
    calls = []

    def model(*args, **kwargs):
        calls.append(args)
        result = diagram()
        if len(calls) == 1:
            result["frames"][0]["edges"][0]["target"] = "missing"
        return result

    ai.structured = model
    assert client.post(endpoint, json={"topic": " "}, headers=headers(student)).status_code == 422
    response = client.post(endpoint, json=body, headers=headers(student))
    assert response.status_code == 200, response.text
    assert response.json() == diagram()
    assert len(calls) == 2
    assert client.post(endpoint, json=body, headers=headers(student)).status_code == 200
    assert client.post(endpoint, json=body, headers=headers(student)).status_code == 429


def test_lab_rejects_generated_code(client):
    _, student = account(client)
    ai = client.app.state.ai
    ai.settings = replace(ai.settings, llm_url="http://example.test", llm_model="test")
    result = diagram()
    result["frames"][0]["nodes"][0]["javascript"] = "alert(1)"
    ai.structured = lambda *args, **kwargs: result
    response = client.post("/lab/generate", json={"topic": "水循環"}, headers=headers(student))
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "lab_generation_failed"

def test_course_lab_scope_is_strict(client):
    from test_courses import create

    _, teacher = account(client, "teacher")
    body, student = account(client)
    _, other = account(client)
    sql = create(client, teacher, "資料庫系統｜SQL JOIN 實作", "published")
    algorithms = create(client, teacher, "演算法實驗", "published")
    biology = create(client, teacher, "光合作用", "published")
    for course in (sql, algorithms, biology):
        assert client.post(f"/courses/{course}/enrollments", headers=headers(teacher),
                           json={"email": body["email"]}).status_code == 200
    auth = headers(student)
    assert client.get(f"/lab/courses/{sql}").status_code == 401
    assert client.get(f"/lab/courses/{sql}", headers=headers(other)).status_code == 404
    assert client.get(f"/lab/courses/{sql}", headers=auth).json() == {
        "scope": "sql", "presets": [], "topics": []
    }
    assert client.get(f"/lab/courses/{algorithms}", headers=auth).json()["presets"] == [
        "hanoi", "sorting", "binary_search"
    ]
    assert client.get(f"/lab/courses/{biology}", headers=auth).json() == {
        "scope": "course", "presets": [], "topics": ["光合作用"]
    }
    ai = client.app.state.ai
    ai.settings = replace(ai.settings, llm_url="http://example.test", llm_model="test")
    calls = []
    def model(*args, **kwargs):
        calls.append(args)
        return diagram()
    ai.structured = model
    for topic in ("河內塔", "光合作用", "LEFT JOIN"):
        response = client.post("/lab/generate", headers=auth, json={"course_id": sql, "topic": topic})
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "sql_lab_fixed_topics"
    response = client.post("/lab/generate", headers=auth, json={"course_id": biology, "topic": "河內塔"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "lab_topic_outside_course"
    assert not calls
    response = client.post("/lab/generate", headers=auth, json={"course_id": biology, "topic": "光合作用"})
    assert response.status_code == 200
    assert len(calls) == 1
