"""Extract only the answer string from an incomplete structured completion."""
import json


def answer_preview(source: str) -> str:
    decoder = json.JSONDecoder()
    index = 0
    fields = {}

    def skip_space(position):
        while position < len(source) and source[position].isspace():
            position += 1
        return position

    def partial_string(start):
        # A token can end midway through a JSON escape or Unicode surrogate pair.
        tail = source[start:]
        if not tail.startswith('"'):
            return ""
        for trim in range(min(12, len(tail)-1) + 1):
            candidate = tail[:len(tail)-trim] + '"'
            try:
                value = json.loads(candidate)
                if isinstance(value, str):
                    value.encode("utf-8")
                    return value
            except (ValueError, UnicodeError):
                continue
        return ""

    index = skip_space(index)
    if index >= len(source) or source[index] != "{":
        return ""
    index += 1
    while index < len(source):
        index = skip_space(index)
        try:
            key, index = decoder.raw_decode(source, index)
            index = skip_space(index)
            if not isinstance(key, str) or index >= len(source) or source[index] != ":":
                break
            index = skip_space(index+1)
            try:
                value, index = decoder.raw_decode(source, index)
            except ValueError:
                if key == "answer":
                    fields[key] = partial_string(index)
                break
            fields[key] = value
            index = skip_space(index)
            if index >= len(source) or source[index] != ",":
                break
            index += 1
        except ValueError:
            break
    answer = fields.get("answer")
    if fields.get("status") not in ("answered", "partial") or not isinstance(answer, str):
        return ""
    try:
        answer.encode("utf-8")
    except UnicodeError:
        return ""
    return answer[:8000]
