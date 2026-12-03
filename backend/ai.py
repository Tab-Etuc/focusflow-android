import json

import httpx
import numpy as np


class ProviderError(RuntimeError):
    """A sanitized error safe to expose to application clients."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class AI:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.client = httpx.Client(
            timeout=httpx.Timeout(90, connect=10),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            transport=transport,
        )

    def close(self):
        self.client.close()

    @property
    def configured(self):
        return {
            "llm": bool(self.settings.llm_url and self.settings.llm_model),
            "embedding": bool(self.settings.embedding_url and self.settings.embedding_model),
        }

    def _post(self, url, credential, endpoint, payload):
        if not url:
            raise ProviderError("provider_not_configured")
        try:
            headers = {"Authorization": "Bearer " + credential} if credential else {}
            response = self.client.post(url.rstrip("/") + endpoint, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException:
            raise ProviderError("provider_timeout") from None
        except httpx.HTTPStatusError as error:
            code = "provider_rate_limited" if error.response.status_code == 429 else "provider_http_error"
            raise ProviderError(code) from None
        except (httpx.HTTPError, ValueError):
            raise ProviderError("provider_unavailable") from None

    def embed(self, texts):
        if not texts or not self.configured["embedding"]:
            raise ProviderError("embedding_not_configured" if texts else "empty_embedding_input")
        result = self._post(
            self.settings.embedding_url, self.settings.embedding_key, "/embeddings",
            {"model": self.settings.embedding_model, "input": texts},
        )
        try:
            rows = sorted(result["data"], key=lambda item: item["index"])
            if [row["index"] for row in rows] != list(range(len(texts))):
                raise ValueError("invalid indices")
            vectors = np.asarray([row["embedding"] for row in rows], dtype=np.float32)
            if vectors.ndim != 2 or vectors.shape[1] == 0 or not np.isfinite(vectors).all():
                raise ValueError("invalid vectors")
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or np.any(norms == 0):
                raise ValueError("invalid norms")
            return vectors / norms
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ProviderError("invalid_embedding_response") from None

    def structured(self, system, payload, schema_name, schema, max_tokens=1200):
        if not self.configured["llm"]:
            raise ProviderError("llm_not_configured")
        result = self._post(
            self.settings.llm_url, self.settings.llm_key, "/chat/completions",
            {
                "model": self.settings.llm_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": schema_name, "strict": True, "schema": schema,
                }},
                "max_tokens": max_tokens, "temperature": 0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        try:
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ValueError("truncated response")
            output = json.loads(choice["message"]["content"])
            if not isinstance(output, dict):
                raise ValueError("expected object")
            return output
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("invalid_llm_response") from None
