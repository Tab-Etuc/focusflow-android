from backend import voice
from test_session import account, headers


def test_voice_auth_cache_and_provider_failure(client, monkeypatch):
    _, student = account(client)
    _, teacher = account(client, "teacher")
    calls = []
    monkeypatch.setattr(voice, "_usage", {})
    voice.cached_voice.cache_clear()
    async def synthesize(text, speaker):
        calls.append((text, speaker))
        if text == "故障":
            raise voice.VoiceError("provider unavailable")
        return b"ID3" + b"x" * 2048
    monkeypatch.setattr(voice, "synthesize_voice", synthesize)
    try:
        url = "/classroom/speech"
        data = {"text": "LEFT JOIN 保留左表", "speaker": "teacher"}
        assert client.post(url, json=data).status_code == 401
        assert client.post(url, headers=headers(teacher), json=data).status_code == 403
        auth = headers(student)
        for _ in range(2):
            result = client.post(url, headers=auth, json=data)
            assert result.status_code == 200
            assert result.headers["content-type"] == "audio/mpeg"
            assert result.content.startswith(b"ID3")
        assert len(calls) == 1
        assert client.post(url, headers=auth, json={**data, "speaker": "student"}).status_code == 200
        assert len(calls) == 2
        assert calls[0][1] != calls[1][1]
        assert client.post(url, headers=auth, json={**data, "text": " "}).status_code == 422
        assert client.post(url, headers=auth, json={**data, "text": "x"*281}).status_code == 422
        assert client.post(url, headers=auth, json={**data, "text": "故障"}).status_code == 503
    finally:
        voice.cached_voice.cache_clear()
