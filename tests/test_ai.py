import json

import httpx
import numpy as np
import pytest

from backend.ai import AI, ProviderError
from backend.config import Settings


def test_provider_contract(tmp_path):
    def response(request):
        data = json.loads(request.content)
        if request.url.path.endswith("/embeddings"):
            assert data["model"] == "embed"
            return httpx.Response(200, json={"data": [
                {"index": 1, "embedding": [0, 4]}, {"index": 0, "embedding": [3, 0]},
            ]})
        assert data["model"] == "chat"
        assert data["response_format"]["json_schema"]["strict"] is True
        return httpx.Response(200, json={"choices": [
            {"message": {"content": '{"answer":"左表"}'}, "finish_reason": "stop"}
        ]})

    settings = Settings(tmp_path, llm_url="https://example.test/v1", llm_model="chat",
                        embedding_url="https://example.test/v1", embedding_model="embed")
    ai = AI(settings, httpx.MockTransport(response))
    try:
        assert np.allclose(ai.embed(["one", "two"]), [[1, 0], [0, 1]])
        assert ai.structured("test", {}, "test", {"type":"object"}) == {"answer":"左表"}
    finally:
        ai.close()


@pytest.mark.parametrize("data", [
    [{"index": 0, "embedding": [0, 0]}],
    [{"index": 1, "embedding": [1, 0]}],
    [{"index": 0, "embedding": [float("inf"), 0]}],
])
def test_embedding_rejects_corrupt_vectors(tmp_path, data):
    def response(request):
        return httpx.Response(200, content=json.dumps({"data": data}))
    ai = AI(Settings(tmp_path, embedding_url="https://example.test/v1", embedding_model="embed"),
            httpx.MockTransport(response))
    try:
        with pytest.raises(ProviderError, match="invalid_embedding_response"):
            ai.embed(["test"])
    finally:
        ai.close()


def test_provider_errors_are_sanitized(tmp_path):
    ai = AI(Settings(tmp_path, embedding_url="https://example.test/v1", embedding_model="embed"),
            httpx.MockTransport(lambda _: httpx.Response(429, text="private upstream body")))
    try:
        with pytest.raises(ProviderError, match="^provider_rate_limited$"):
            ai.embed(["test"])
    finally:
        ai.close()
