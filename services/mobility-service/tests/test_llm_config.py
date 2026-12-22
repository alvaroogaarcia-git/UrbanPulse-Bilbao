import pytest

pytest.importorskip("pydantic_settings")

from app.config import Settings  # noqa: E402


def test_no_key_disables_assistant():
    assert Settings(openai_api_key="", gemini_api_key="").llm() is None


def test_auto_prefers_openai_then_gemini():
    assert Settings(openai_api_key="o", gemini_api_key="g").llm()[0] == "openai"
    p, key, model, url = Settings(openai_api_key="", gemini_api_key="g").llm()
    assert (p, key) == ("gemini", "g") and url.startswith("https://generativelanguage.googleapis.com/")


def test_forced_provider():
    assert Settings(llm_provider="gemini", openai_api_key="o", gemini_api_key="g").llm()[0] == "gemini"
    assert Settings(llm_provider="openai", openai_api_key="", gemini_api_key="g").llm() is None
