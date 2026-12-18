from pathlib import Path

import pytest

from src.config.loader import parse_and_validate


@pytest.fixture
def config():
    return parse_and_validate((Path(__file__).parent / "fixtures/job_search_config.yaml").read_text())


@pytest.fixture
def config_v2():
    return parse_and_validate((Path(__file__).parent / "fixtures/job_search_config_v2.yaml").read_text())


@pytest.fixture(autouse=True)
def _no_machine_ai_key(monkeypatch, tmp_path):
    """Radar tests never read this machine's OpenRouter key file or call OpenRouter to check it."""
    try:
        from careeros import alerts, keys
    except ImportError:
        return
    monkeypatch.setattr(alerts, "TOPIC_FILE", tmp_path / "no-ntfy.env")  # never a real phone alert from a test
    monkeypatch.delenv("COS_NTFY_TOPIC", raising=False)
    monkeypatch.setattr(keys, "KEY_FILE", tmp_path / "no-openrouter.env")
    monkeypatch.setattr(keys, "key_status", lambda *a, **k: {"ok": True, "status": 200, "remaining": 40.0})
