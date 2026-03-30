from __future__ import annotations

# ruff: noqa: I001

import json
from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from app.services.llm_service import LLMParseError, LiteLLMAdapter


class DemoResponse(BaseModel):
    diagnosis: str
    confidence: float


def _litellm_payload(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


@pytest.mark.asyncio
async def test_complete_returns_valid_pydantic_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mocked = AsyncMock(
        return_value=_litellm_payload('{"diagnosis": "帕金森病", "confidence": 0.92}')
    )
    monkeypatch.setattr("app.services.llm_service.litellm.acompletion", mocked)

    adapter = LiteLLMAdapter(
        model="openai/gpt-4o-mini", api_key="fake-key", cache_enabled=False
    )

    result = await adapter.complete(
        prompt="患者有静止性震颤",
        system_prompt="你是神经内科助手",
        response_model=DemoResponse,
    )

    assert isinstance(result, DemoResponse)
    assert result.diagnosis == "帕金森病"
    assert mocked.await_count == 1


@pytest.mark.asyncio
async def test_complete_retries_after_parse_failure_and_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mocked = AsyncMock(
        side_effect=[
            _litellm_payload("not-a-json"),
            _litellm_payload('{"diagnosis": "多发性硬化", "confidence": 0.81}'),
        ]
    )
    monkeypatch.setattr("app.services.llm_service.litellm.acompletion", mocked)

    adapter = LiteLLMAdapter(
        model="anthropic/claude-3-5-sonnet-20241022",
        api_key="fake-key",
        cache_enabled=False,
    )

    result = await adapter.complete(
        prompt="患者反复视神经炎",
        system_prompt="你是神经内科助手",
        response_model=DemoResponse,
        max_retries=3,
    )

    assert result.diagnosis == "多发性硬化"
    assert mocked.await_count == 2

    second_call = mocked.await_args_list[1]
    messages = second_call.kwargs["messages"]
    assert any("无法解析" in message["content"] for message in messages)


@pytest.mark.asyncio
async def test_complete_raises_parse_error_after_max_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mocked = AsyncMock(return_value=_litellm_payload("invalid-json"))
    monkeypatch.setattr("app.services.llm_service.litellm.acompletion", mocked)

    adapter = LiteLLMAdapter(
        model="qwen/qwen-plus", api_key="fake-key", cache_enabled=False
    )

    with pytest.raises(LLMParseError):
        await adapter.complete(
            prompt="患者乏力",
            system_prompt="你是神经内科助手",
            response_model=DemoResponse,
            max_retries=3,
        )

    assert mocked.await_count == 3


@pytest.mark.asyncio
async def test_cache_hit_returns_cached_response_without_litellm_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    mocked = AsyncMock(
        return_value=_litellm_payload('{"diagnosis": "ALS", "confidence": 0.77}')
    )
    monkeypatch.setattr("app.services.llm_service.litellm.acompletion", mocked)

    cache_dir = tmp_path / ".llm_cache"
    adapter = LiteLLMAdapter(
        model="deepseek/deepseek-chat",
        api_key="fake-key",
        cache_enabled=True,
        cache_dir=str(cache_dir),
    )

    first = await adapter.complete(
        prompt="进行性肌无力",
        system_prompt="你是神经内科助手",
        response_model=DemoResponse,
    )
    second = await adapter.complete(
        prompt="进行性肌无力",
        system_prompt="你是神经内科助手",
        response_model=DemoResponse,
    )

    assert first.diagnosis == second.diagnosis == "ALS"
    assert mocked.await_count == 1


@pytest.mark.asyncio
async def test_cache_miss_calls_litellm_and_saves_cache_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    mocked = AsyncMock(
        return_value=_litellm_payload(
            '{"diagnosis": "帕金森综合征", "confidence": 0.71}'
        )
    )
    monkeypatch.setattr("app.services.llm_service.litellm.acompletion", mocked)

    cache_dir = tmp_path / ".llm_cache"
    adapter = LiteLLMAdapter(
        model="openai/gpt-4o-mini",
        api_key="fake-key",
        cache_enabled=True,
        cache_dir=str(cache_dir),
    )

    result = await adapter.complete(
        prompt="运动迟缓",
        system_prompt="你是神经内科助手",
        response_model=DemoResponse,
    )

    key = adapter._get_cache_key("运动迟缓", "你是神经内科助手", "openai/gpt-4o-mini")
    cache_file = cache_dir / f"{key}.json"

    assert result.diagnosis == "帕金森综合征"
    assert mocked.await_count == 1
    assert cache_file.exists()
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    assert payload["content"]
