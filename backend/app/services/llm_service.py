from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, AsyncIterator, Protocol, Type, TypeVar, runtime_checkable

import litellm
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


class LLMParseError(LLMError):
    pass


class LLMTimeoutError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


@runtime_checkable
class LLMServiceProtocol(Protocol):
    async def complete(
        self,
        prompt: str,
        system_prompt: str,
        response_model: Type[BaseModel],
        max_retries: int = 3,
    ) -> BaseModel: ...

    async def complete_raw(self, prompt: str, system_prompt: str) -> str: ...

    async def complete_stream(
        self, prompt: str, system_prompt: str
    ) -> AsyncIterator[str]: ...


class LiteLLMAdapter:
    def __init__(
        self,
        model: str,
        api_key: str,
        cache_enabled: bool | None = None,
        cache_dir: str | None = None,
    ):
        self.model = model
        self.api_key = api_key
        self.cache_enabled = self._resolve_cache_enabled(cache_enabled)
        if cache_dir is None:
            cache_dir = str(Path(__file__).resolve().parents[2] / ".llm_cache")
        self.cache_dir = Path(cache_dir)
        if self.cache_enabled:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    async def complete(
        self,
        prompt: str,
        system_prompt: str,
        response_model: Type[T],
        max_retries: int = 3,
    ) -> T:
        cached_content = self._read_cache(prompt=prompt, system_prompt=system_prompt)
        if cached_content is not None:
            return self._parse_response(cached_content, response_model)

        current_prompt = prompt
        last_error: Exception | None = None

        for attempt in range(1, max_retries + 1):
            try:
                content = await self._call_completion(
                    prompt=current_prompt,
                    system_prompt=system_prompt,
                    json_mode=True,
                )
                parsed = self._parse_response(content, response_model)
                self._write_cache(
                    prompt=prompt,
                    system_prompt=system_prompt,
                    content=content,
                )
                return parsed
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                if attempt == max_retries:
                    break
                current_prompt = self._build_correction_prompt(
                    original_prompt=prompt,
                    invalid_content=(
                        content if "content" in locals() else "<empty-response>"
                    ),
                    parse_error=str(exc),
                )
            except LLMError:
                raise
            except Exception as exc:
                raise self._map_error(exc) from exc

        raise LLMParseError(f"LLM JSON解析失败，超过最大重试次数: {last_error}")

    async def complete_raw(self, prompt: str, system_prompt: str) -> str:
        try:
            return await self._call_completion(
                prompt=prompt,
                system_prompt=system_prompt,
                json_mode=False,
            )
        except Exception as exc:
            raise self._map_error(exc) from exc

    async def complete_stream(
        self, prompt: str, system_prompt: str
    ) -> AsyncIterator[str]:
        kwargs = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": True,
        }
        if self.api_key:
            kwargs["api_key"] = self.api_key

        try:
            stream = await litellm.acompletion(**kwargs)
            async for chunk in stream:
                token = self._extract_stream_token(chunk)
                if token:
                    yield token
        except Exception as exc:
            raise self._map_error(exc) from exc

    def _resolve_cache_enabled(self, cache_enabled: bool | None) -> bool:
        if cache_enabled is not None:
            return cache_enabled
        raw = os.getenv("LLM_CACHE_ENABLED", "false").strip().lower()
        return raw in {"1", "true", "yes", "on"}

    def _get_cache_key(self, prompt: str, system_prompt: str, model: str) -> str:
        content = f"{model}:{system_prompt}:{prompt}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

    def _cache_file(self, prompt: str, system_prompt: str) -> Path:
        key = self._get_cache_key(prompt, system_prompt, self.model)
        return self.cache_dir / f"{key}.json"

    def _read_cache(self, prompt: str, system_prompt: str) -> str | None:
        if not self.cache_enabled:
            return None
        file_path = self._cache_file(prompt, system_prompt)
        if not file_path.exists():
            return None
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        return str(payload.get("content", ""))

    def _write_cache(self, prompt: str, system_prompt: str, content: str) -> None:
        if not self.cache_enabled:
            return
        file_path = self._cache_file(prompt, system_prompt)
        payload = {
            "model": self.model,
            "system_prompt": system_prompt,
            "prompt": prompt,
            "content": content,
        }
        file_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    async def _call_completion(
        self,
        prompt: str,
        system_prompt: str,
        json_mode: bool,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
        }
        if self.api_key:
            kwargs["api_key"] = self.api_key
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await litellm.acompletion(**kwargs)
        return self._extract_content(response)

    def _extract_content(self, response: Any) -> str:
        if isinstance(response, dict):
            return str(response["choices"][0]["message"]["content"])

        choices = getattr(response, "choices", None)
        if not choices:
            raise LLMParseError("LLM响应缺少choices字段")
        message = getattr(choices[0], "message", None)
        if message is None:
            raise LLMParseError("LLM响应缺少message字段")
        content = getattr(message, "content", None)
        if content is None:
            raise LLMParseError("LLM响应缺少content字段")
        return str(content)

    def _extract_stream_token(self, chunk: Any) -> str:
        if isinstance(chunk, dict):
            return str(
                chunk.get("choices", [{}])[0].get("delta", {}).get("content", "") or ""
            )

        choices = getattr(chunk, "choices", None)
        if not choices:
            return ""
        delta = getattr(choices[0], "delta", None)
        if delta is None:
            return ""
        return str(getattr(delta, "content", "") or "")

    def _parse_response(self, content: str, response_model: Type[T]) -> T:
        payload = json.loads(content)
        return response_model.model_validate(payload)

    def _build_correction_prompt(
        self, original_prompt: str, invalid_content: str, parse_error: str
    ) -> str:
        return (
            "上一次输出无法解析为目标JSON，请修正后仅输出JSON对象，不要输出任何解释文本。\n\n"
            f"原始任务:\n{original_prompt}\n\n"
            f"错误信息:\n{parse_error}\n\n"
            f"上一次输出:\n{invalid_content}\n"
        )

    def _map_error(self, exc: Exception) -> LLMError:
        name = exc.__class__.__name__.lower()
        if "timeout" in name:
            return LLMTimeoutError(str(exc))
        if "ratelimit" in name or "rate_limit" in name:
            return LLMRateLimitError(str(exc))
        return LLMError(str(exc))
