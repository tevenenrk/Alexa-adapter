from config import Config
from gemini_client import GeminiError, StructuredNote
from note_pipeline import NotePipeline


class FakeKeep:
    def __init__(self):
        self.saved = []

    def save(self, note):
        self.saved.append(note)
        return "keep-id-1"


class FailingGemini:
    def structure(self, text):
        raise GeminiError("boom")


class OkGemini:
    def structure(self, text):
        return StructuredNote(title="Zakupy", items=["Mleko"], is_list=True)


def test_gemini_failure_falls_back_to_raw_text():
    keep = FakeKeep()
    result = NotePipeline(Config(), gemini=FailingGemini(), keep=keep).create_note(" buy milk ")
    assert result.keep_id == "keep-id-1"
    assert keep.saved[0].text == "Buy milk" and not keep.saved[0].used_gemini


def test_gemini_result_is_saved():
    keep = FakeKeep()
    NotePipeline(Config(), gemini=OkGemini(), keep=keep).create_note("buy milk")
    assert keep.saved[0].is_list and keep.saved[0].items == ["Mleko"]


def test_without_api_key_uses_fallback():
    keep = FakeKeep()
    pipeline = NotePipeline(Config(gemini_api_key=""), keep=keep)
    assert pipeline.gemini is None
    pipeline.create_note("hello")
    assert keep.saved[0].title == "Hello"


def test_config_env(monkeypatch):
    monkeypatch.setenv("ALLOWED_USER_IDS", "a, b")
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "")
    monkeypatch.setenv("ASYNC_MODE", "true")
    cfg = Config.load()
    assert cfg.allowed_user_ids == ["a", "b"]
    assert cfg.gemini_thinking_budget is None and cfg.async_mode
    assert set(cfg.missing()) == {"google_email", "google_master_token", "gemini_api_key"}
