import json
import logging
import time

import httpx
import numpy as np


class ProviderError(RuntimeError):
    """A sanitized error safe to expose to application clients."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class AI:
    def __init__(self, settings, transport=None, usage_db=None):
        self.settings = settings
        self.usage_db = usage_db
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

    def record_usage(self, provider, model, usage):
        if self.usage_db is None:
            return
        usage = usage if isinstance(usage,dict) else {}
        def count(name):
            value = usage.get(name)
            return value if type(value) is int and 0<=value<2**63 else None
        try:
            with self.usage_db.transaction() as conn:
                conn.execute("INSERT INTO ai_usage(provider,model,prompt_tokens,completion_tokens,created_at) VALUES(?,?,?,?,?)",
                             (provider,model,count("prompt_tokens"),count("completion_tokens"),int(time.time())))
        except Exception:
            logging.getLogger(__name__).warning("AI usage persistence failed")

    def _post(self, url, credential, endpoint, payload):
        if not url:
            raise ProviderError("provider_not_configured")
        try:
            headers = {"Authorization": "Bearer " + credential} if credential else {}
            response = self.client.post(url.rstrip("/") + endpoint, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            if isinstance(result,dict):
                self.record_usage("embedding" if endpoint=="/embeddings" else "llm",payload["model"],result.get("usage"))
            return result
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

    def _completion_body(self, system, payload, schema_name, schema, max_tokens):
        if not self.configured["llm"]:
            raise ProviderError("llm_not_configured")
        return {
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
        }

    @staticmethod
    def _decode_completion(result):
        try:
            choice = result["choices"][0]
            if choice.get("finish_reason") not in ("stop", None):
                raise ValueError("incomplete response")
            output = json.loads(choice["message"]["content"])
            if not isinstance(output, dict):
                raise ValueError("expected object")
            return output
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("invalid_llm_response") from None

    def structured(self, system, payload, schema_name, schema, max_tokens=1200):
        body = self._completion_body(system, payload, schema_name, schema, max_tokens)
        return self._decode_completion(self._post(
            self.settings.llm_url, self.settings.llm_key, "/chat/completions", body,
        ))

    def structured_stream(self, system, payload, schema_name, schema, on_delta, max_tokens=1200):
        body = self._completion_body(system, payload, schema_name, schema, max_tokens)
        headers = {"Authorization": "Bearer " + self.settings.llm_key} if self.settings.llm_key else {}
        url = self.settings.llm_url.rstrip("/") + "/chat/completions"
        content, finish, usage = "", None, None
        try:
            with self.client.stream("POST", url, headers=headers, json={**body, "stream": True}) as response:
                response.raise_for_status()
                if "text/event-stream" not in response.headers.get("content-type", "").lower():
                    response.read()
                    result=response.json()
                    self.record_usage("llm",body["model"],result.get("usage") if isinstance(result,dict) else None)
                    return self._decode_completion(result)
                started = time.monotonic()
                for line in response.iter_lines():
                    if time.monotonic() - started > 180:
                        raise ProviderError("provider_timeout")
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    result=json.loads(data)
                    if result.get("usage") is not None:
                        usage=result["usage"]
                    choices = result["choices"]
                    if not choices:
                        continue
                    choice = choices[0]
                    finish = choice.get("finish_reason") or finish
                    delta = choice.get("delta", {}).get("content")
                    if delta:
                        if not isinstance(delta, str):
                            raise ValueError("invalid content delta")
                        content += delta
                        if len(content) > 64000:
                            raise ValueError("oversized response")
                        on_delta(content)
                if finish != "stop":
                    raise ValueError("incomplete streamed response")
                return self._decode_completion({"choices": [
                    {"message": {"content": content}, "finish_reason": finish}
                ]})
        except httpx.TimeoutException:
            raise ProviderError("provider_timeout") from None
        except httpx.HTTPStatusError as error:
            if not content and error.response.status_code in (400, 405, 415, 422):
                return self.structured(system, payload, schema_name, schema, max_tokens)
            code = "provider_rate_limited" if error.response.status_code == 429 else "provider_http_error"
            raise ProviderError(code) from None
        except httpx.HTTPError:
            raise ProviderError("provider_unavailable") from None
        except (KeyError, IndexError, AttributeError, TypeError, ValueError):
            raise ProviderError("invalid_llm_response") from None
