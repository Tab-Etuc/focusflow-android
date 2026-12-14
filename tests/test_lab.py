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
