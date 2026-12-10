import json


def parse_json_object(text: str) -> tuple[object | None, str]:
    try:
        return json.loads(text.strip()), ""
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for index in range(len(text) - 1, -1, -1):
        if text[index] != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        return value, ""
    return None, "invalid_json"
