import json
import time

from backend.ai import AI, ProviderError
from backend.config import Settings


def main():
    provider = AI(Settings.from_env())
    try:
        start = time.monotonic()
        vectors = provider.embed(["資料庫 JOIN 合併資料", "關聯式資料庫包含資料表"])
        embedding_ms = round((time.monotonic() - start) * 1000)
        start = time.monotonic()
        output = provider.structured(
            "請根據輸入的合成教材回答，使用繁體中文。",
            {"text": "課堂示例：LEFT JOIN 保留左表所有資料列。", "question": "LEFT JOIN 保留哪張表？"},
            "probe",
            {"type": "object", "properties": {"answer": {"type": "string"}},
             "required": ["answer"], "additionalProperties": False}, max_tokens=128,
        )
        if not isinstance(output.get("answer"), str) or not output["answer"].strip():
            raise ProviderError("invalid_probe_answer")
        print(json.dumps({"embedding_dimension": int(vectors.shape[1]), "embedding_ms": embedding_ms,
                          "llm_ms": round((time.monotonic()-start)*1000),
                          "structured_answer": output["answer"]}, ensure_ascii=False))
    except ProviderError as error:
        print(json.dumps({"error": error.code}))
        raise SystemExit(1)
    finally:
        provider.close()


if __name__ == "__main__":
    main()
