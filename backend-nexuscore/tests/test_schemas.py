from pydantic import ValidationError
import pytest

from app.config import Settings
from app.llm import resolve_endpoint, resolve_model
from app.schemas import LlmOverride, RetrieveRequest, TurnRequest


def test_turn_rejects_empty_message():
    with pytest.raises(ValidationError):
        TurnRequest(message="   ", system_prompt="copilot staf")


def test_turn_caps_message_length():
    with pytest.raises(ValidationError):
        TurnRequest(message="a" * 2001, system_prompt="copilot staf")


def test_llm_override_beats_env():
    settings = Settings(llm_base_url="https://env.example/v1", llm_api_key="env-key", llm_model="env-model")
    ov = LlmOverride(baseUrl="https://tenant.example/v1", apiKey="tenant-key", model="qwen3.8-max")
    assert resolve_model(settings, "pas", ov)[0] == "qwen3.8-max"
    assert resolve_endpoint(settings, ov) == ("https://tenant.example/v1", "tenant-key")
    assert resolve_model(settings, "pas", None)[0] == "env-model"
    assert resolve_endpoint(settings, None)[1] == "env-key"


def test_retrieve_requires_query():
    with pytest.raises(ValidationError):
        RetrieveRequest(q="x")
    body = RetrieveRequest(q="cek stok")
    assert body.top_k == 5
