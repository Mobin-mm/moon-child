import json
import pytest
from engine import state as st, publisher
from engine.brain import router


@pytest.fixture
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "DIR", tmp_path)
    return tmp_path


@pytest.fixture
def no_llm(monkeypatch):
    def boom(*a, **k):
        raise router.LLMError("no keys")
    monkeypatch.setattr(router, "complete", boom)


@pytest.fixture
def tg(monkeypatch):
    """Mock Telegram: records every API call."""
    calls = []

    def fake(method, data, files=None):
        calls.append((method, data))
        return {"message_id": 100 + len(calls)}
    monkeypatch.setattr(publisher, "_call", fake)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "admin")
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "@chan")
    return calls
