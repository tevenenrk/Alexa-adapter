import json

import pytest

from gemini_client import GeminiClient, GeminiError, StructuredNote, parse_response


def _payload(obj):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]}


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, headers, timeout, json):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self.responses.pop(0)


def test_parse_list():
    note = parse_response(_payload({"title": "Zakupy", "type": "list",
                                    "items": ["Mleko", "Jajka", " "], "labels": ["zakupy"]}))
    assert note.is_list and note.items == ["Mleko", "Jajka"] and note.labels == ["zakupy"]


def test_parse_note():
    note = parse_response(_payload({"title": "Spotkanie", "type": "note",
                                    "text": "Spotkanie o 17:00."}))
    assert not note.is_list and note.text == "Spotkanie o 17:00."


def test_list_without_items_becomes_note():
    note = parse_response(_payload({"title": "X", "type": "list", "text": "abc"}))
    assert not note.is_list and note.text == "abc"


def test_parse_errors():
    with pytest.raises(GeminiError):
        parse_response({"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(GeminiError):
        parse_response({"candidates": [{"content": {"parts": [{"text": "nie json"}]}}]})
    with pytest.raises(GeminiError):
        parse_response(_payload({"title": "", "type": "note"}))


def test_client_request_and_thinking_retry():
    ok = FakeResp(200, _payload({"title": "T", "type": "note", "text": "x"}))
    session = FakeSession([FakeResp(400, "thinking_budget is not supported"), ok])
    client = GeminiClient("KEY", "gemini-flash-latest", session=session, language="polski")
    note = client.structure("buy milk")
    assert note.title == "T"
    first, second = session.calls
    assert first["headers"]["x-goog-api-key"] == "KEY"
    assert "gemini-flash-latest:generateContent" in first["url"]
    assert "thinkingConfig" in first["json"]["generationConfig"]
    assert "thinkingConfig" not in second["json"]["generationConfig"]
    assert "polski" in first["json"]["systemInstruction"]["parts"][0]["text"]


def test_client_http_error():
    client = GeminiClient("KEY", "m", session=FakeSession([FakeResp(403, "denied")]))
    with pytest.raises(GeminiError):
        client.structure("x")


def test_fallback():
    note = StructuredNote.fallback("buy milk eggs bread butter cheese ham and jam")
    assert note.title == "Buy milk eggs bread butter cheese…"
    assert note.text.startswith("Buy milk") and not note.used_gemini
