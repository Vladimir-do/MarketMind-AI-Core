"""Native Anthropic Messages API provider."""

from __future__ import annotations

import time

import aiohttp

from app.ai_recommendation.provider import AIResponse
from app.ai_recommendation.providers.base import BaseAIProvider

DEFAULT_ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"
_DEFAULT_BASE_URL = "https://api.anthropic.com"
_API_VERSION = "2023-06-01"


class AnthropicProvider(BaseAIProvider):
    """Claude provider using POST /v1/messages, not OpenAI chat completions."""

    def __init__(
        self,
        api_key: str = "",
        model: str = DEFAULT_ANTHROPIC_MODEL,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> None:
        super().__init__(api_key=api_key, model=model, base_url=base_url, timeout=timeout)

    @property
    def model(self) -> str:
        return self._model

    @property
    def base_url(self) -> str:
        return self._base_url

    def is_available(self) -> bool:
        return bool(self._api_key and self._base_url)

    def name(self) -> str:
        return "claude"

    async def complete(
        self,
        prompt: str,
        system: str = "",
        max_tokens: int = 2048,
        temperature: float = 0.3,
    ) -> AIResponse:
        url = f"{self._base_url}/v1/messages"
        payload = {
            "model": self._model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": _API_VERSION,
            "content-type": "application/json",
        }
        started = time.monotonic()
        try:
            timeout = aiohttp.ClientTimeout(total=self._timeout, connect=min(self._timeout, 20.0))
            async with (
                aiohttp.ClientSession(timeout=timeout) as session,
                session.post(url, json=payload, headers=headers, allow_redirects=False) as response,
            ):
                try:
                    body = await response.json(content_type=None)
                except ValueError:
                    body = None
                if response.status < 200 or response.status >= 300:
                    error = body.get("error", {}) if isinstance(body, dict) else {}
                    message = error.get("message") if isinstance(error, dict) else error
                    message = str(message or "no JSON error message")
                    if self._api_key:
                        message = message.replace(self._api_key, "<redacted>")
                    message = message[:500]
                    return self._create_error_response(
                        RuntimeError(f"Anthropic HTTP {response.status}: {message}"),
                        prompt,
                        started_at=started,
                        status_code=response.status,
                        stage="http",
                    )
                if not isinstance(body, dict):
                    raise ValueError("Anthropic response is not a JSON object")
                blocks = body.get("content", [])
                if not isinstance(blocks, list):
                    raise ValueError("Anthropic content is not a list")
                text_parts = [
                    block["text"]
                    for block in blocks
                    if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
                ]
                text = "".join(text_parts).strip()
                if not text:
                    raise ValueError("Anthropic response contains no text block")
                usage = body.get("usage", {})
                if not isinstance(usage, dict):
                    usage = {}
                return AIResponse(
                    text=text,
                    model=str(body.get("model") or self._model),
                    input_tokens=int(usage.get("input_tokens") or 0),
                    output_tokens=int(usage.get("output_tokens") or 0),
                    latency_ms=self._elapsed_ms(started),
                )
        except TimeoutError as exc:
            return self._create_error_response(exc, prompt, started_at=started, stage="request_timeout")
        except aiohttp.ClientError as exc:
            return self._create_error_response(exc, prompt, started_at=started, stage="network")
        except Exception as exc:
            return self._create_error_response(exc, prompt, started_at=started, stage="parse")
