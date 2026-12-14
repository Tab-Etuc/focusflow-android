from dataclasses import replace

from backend.ai import ProviderError
from test_session import account, headers


def model_response():
    return {
        "title": "二分搜尋",
        "scenes": [{
            "title": f"步驟 {i}", "teacher": "比較中間元素", "student": "接著縮小區間嗎？",
            "layout": "flow",
            "nodes": [{"label": "排序資料", "detail": "取中點"}, {"label": "縮小區間", "detail": "繼續搜尋"}],
        } for i in range(3)],
        "quiz": {"question": "二分搜尋需要什麼前提？", "options": ["已排序", "隨機", "重複資料"],
                 "correct_index": 0, "explanation": "已排序才能安全排除一半。",
                 "remediation": "回到中點比較的圖解。", "review_scene": 1},
    }


def configure(client, implementation):
    ai = client.app.state.ai
    ai.settings = replace(ai.settings, llm_url="http://provider.example.test", llm_model="test")
    ai.structured = implementation


def test_classroom_auth_validation_quota_and_independent_users(client):
    endpoint = "/classroom/generate"
    body = {"topic": "二分搜尋"}
    _, student = account(client)
    _, teacher = account(client, "teacher")
    _, other = account(client)
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, headers=headers(teacher), json=body).status_code == 403
    assert client.post(endpoint, headers=headers(student), json=body).status_code == 503
    calls = []

    def generate(system, payload, schema_name, schema, max_tokens):
        calls.append(schema_name)
        if schema_name == "classroom_review":
            assert payload["lesson"] == model_response()
            return {"supported": True, "issue": ""}
        assert schema_name == "classroom_lesson"
        assert payload == body
        return model_response()

    configure(client, generate)
    for invalid in ({"topic": " "}, {"topic": "x" * 61}, {**body, "code": "unexpected"}):
        assert client.post(endpoint, headers=headers(student), json=invalid).status_code == 422
    for _ in range(3):
        response = client.post(endpoint, headers=headers(student), json=body)
        assert response.status_code == 200, response.text
        assert response.json() == model_response()
    assert client.post(endpoint, headers=headers(student), json=body).status_code == 429
    assert client.post(endpoint, headers=headers(other), json=body).status_code == 200
    assert calls == ["classroom_lesson", "classroom_review"] * 4


def test_classroom_rejects_invalid_model_data_and_handles_provider_failure(client):
    _, student = account(client)
    endpoint = "/classroom/generate"
    auth = headers(student)
    body = {"topic": "測試"}
    output = model_response()
    output["quiz"]["options"] = ["相同", "相同", "不同"]
    configure(client, lambda *args, **kwargs: output)
    response = client.post(endpoint, headers=auth, json=body)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "classroom_generation_failed"
    output = model_response()
    output["scenes"][0]["nodes"][0]["html"] = "<script>alert(1)</script>"
    assert client.post(endpoint, headers=auth, json=body).status_code == 503

    def fail(*args, **kwargs):
        raise ProviderError("provider_timeout")

    configure(client, fail)
    response = client.post(endpoint, headers=auth, json=body)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "provider_timeout"


def test_classroom_reviews_factual_errors_and_retries(client):
    _, student = account(client)
    endpoint = "/classroom/generate"
    body = {"topic": "二分搜尋"}
    calls = []

    def generate(system, payload, schema_name, schema, max_tokens):
        calls.append(schema_name)
        if schema_name == "classroom_review":
            if calls.count("classroom_review") == 1:
                assert payload["lesson"]["scenes"][0]["nodes"][0]["detail"] == "無序也能二分搜尋"
                return {"supported": False, "issue": "二分搜尋需要已排序的資料"}
            return {"supported": True, "issue": ""}
        lesson = model_response()
        if len(calls) == 1:
            lesson["scenes"][0]["nodes"][0]["detail"] = "無序也能二分搜尋"
        else:
            assert payload["review_feedback"] == "二分搜尋需要已排序的資料"
        return lesson

    configure(client, generate)
    response = client.post(endpoint, headers=headers(student), json=body)
    assert response.status_code == 200, response.text
    assert response.json() == model_response()
    assert calls == ["classroom_lesson", "classroom_review"] * 2

    def always_rejected(system, payload, schema_name, schema, max_tokens):
        if schema_name == "classroom_review":
            return {"supported": False, "issue": "教材內容互相矛盾"}
        return model_response()

    configure(client, always_rejected)
    response = client.post(endpoint, headers=headers(student), json=body)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "classroom_generation_failed"
