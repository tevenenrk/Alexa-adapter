import lambda_function as lf
from gemini_client import StructuredNote
from note_pipeline import NoteResult


def _event(request):
    return {
        "version": "1.0",
        "session": {"new": True, "sessionId": "s", "application": {"applicationId": "app"},
                    "user": {"userId": "user-1"}},
        "context": {"System": {"application": {"applicationId": "app"},
                               "user": {"userId": "user-1"}, "apiEndpoint": "https://api"}},
        "request": request,
    }


def _intent(note_value=None):
    slot = {"name": "note"}
    if note_value is not None:
        slot["value"] = note_value
    return _event({"type": "IntentRequest", "requestId": "r", "locale": "en-US",
                   "timestamp": "2026-12-10T10:00:00Z", "dialogState": "STARTED",
                   "intent": {"name": "CreateNoteIntent", "confirmationStatus": "NONE",
                              "slots": {"note": slot}}})


class FakePipeline:
    def __init__(self):
        self.texts = []

    def create_note(self, text):
        self.texts.append(text)
        return NoteResult(StructuredNote(title="Shopping & stuff", items=["Milk", "Eggs"],
                                         is_list=True), "id", 0.1)


def _configure(monkeypatch, **kw):
    cfg = lf.Config(gemini_api_key="k", google_email="e", google_master_token="t", **kw)
    monkeypatch.setattr(lf, "CONFIG", cfg)
    fake = FakePipeline()
    monkeypatch.setattr(lf, "_pipeline", fake)
    return fake


def _speech(resp):
    return resp["response"]["outputSpeech"]["ssml"]


def test_create_note(monkeypatch):
    fake = _configure(monkeypatch)
    resp = lf.lambda_handler(_intent("buy milk and eggs"), None)
    assert fake.texts == ["buy milk and eggs"]
    assert "Saved: Shopping  and  stuff." in _speech(resp)
    assert resp["response"]["card"]["content"] == "• Milk\n• Eggs"
    assert resp["response"]["shouldEndSession"] is True


def test_empty_slot_elicits(monkeypatch):
    fake = _configure(monkeypatch)
    resp = lf.lambda_handler(_intent(), None)
    assert fake.texts == []
    assert resp["response"]["directives"][0]["type"] == "Dialog.ElicitSlot"
    assert resp["response"]["directives"][0]["slotToElicit"] == "note"


def test_unknown_user_rejected(monkeypatch):
    fake = _configure(monkeypatch, allowed_user_ids=["someone-else"])
    resp = lf.lambda_handler(_intent("secret"), None)
    assert fake.texts == [] and "private" in _speech(resp)


def test_missing_config(monkeypatch):
    monkeypatch.setattr(lf, "CONFIG", lf.Config())
    resp = lf.lambda_handler(_intent("x"), None)
    assert "not configured" in _speech(resp)


def test_launch(monkeypatch):
    _configure(monkeypatch)
    resp = lf.lambda_handler(_event({"type": "LaunchRequest", "requestId": "r",
                                     "locale": "en-US", "timestamp": "2026-12-10T10:00:00Z"}), None)
    assert "What should I note" in _speech(resp)
    assert resp["response"]["shouldEndSession"] is False
