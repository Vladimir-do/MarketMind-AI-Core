import json
import os
import ssl
from urllib.parse import quote

import aiohttp

from app.ai_recommendation.providers.models import DEFAULT_GEMINI_MODEL, DEFAULT_GROK_MODEL, DEFAULT_GROQ_MODEL
from app.config import (
    AI_PROVIDER,
    ANTHROPIC_API_KEY,
    GEMINI_API_KEY,
    GROK_API_KEY,
    GROQ_API_KEY,
    ai_requests_enabled,
    logger,
)

DEFAULT_SYSTEM_PROMPT = "Ты эксперт по анализу цен на маркетплейсах. Отвечай кратко, по делу, на русском языке."


def ai_is_available() -> bool:
    if not ai_requests_enabled():
        return False
    provider = AI_PROVIDER.strip().lower()
    if provider == "claude":
        return bool(ANTHROPIC_API_KEY)
    if provider == "grok":
        return bool(GROK_API_KEY)
    if provider == "gemini":
        return bool(GEMINI_API_KEY)
    if provider == "groq":
        return bool(GROQ_API_KEY)
    return bool(GROQ_API_KEY or GROK_API_KEY or ANTHROPIC_API_KEY or GEMINI_API_KEY)


def ai_missing_message() -> str:
    if not ai_requests_enabled():
        return "AI недоступен: задайте AI_ENABLED=1 для явного включения."
    provider = AI_PROVIDER.strip().lower()
    if provider == "claude":
        return "AI недоступен: добавьте ANTHROPIC_API_KEY в .env"
    if provider == "grok":
        return "AI недоступен: добавьте GROK_API_KEY в .env"
    if provider == "gemini":
        return "AI недоступен: добавьте GEMINI_API_KEY в .env"
    if provider == "groq":
        return "AI недоступен: добавьте GROQ_API_KEY в .env"
    return "AI недоступен: задайте AI_PROVIDER=groq/grok/claude/gemini и соответствующий ключ"


async def ask_ai(
    prompt: str,
    *,
    system: str = DEFAULT_SYSTEM_PROMPT,
    max_tokens: int = 800,
) -> str:
    if not ai_requests_enabled():
        return ai_missing_message()
    provider = AI_PROVIDER.strip().lower()
    if provider == "claude":
        return await _ask_claude(prompt, system=system, max_tokens=max_tokens)
    if provider == "grok":
        return await _ask_grok(prompt, system=system, max_tokens=max_tokens)
    if provider == "gemini":
        return await _ask_gemini(prompt, system=system, max_tokens=max_tokens)
    if provider == "groq":
        return await _ask_groq(prompt, system=system, max_tokens=max_tokens)

    if GROQ_API_KEY:
        return await _ask_groq(prompt, system=system, max_tokens=max_tokens)
    if GROK_API_KEY:
        return await _ask_grok(prompt, system=system, max_tokens=max_tokens)
    if ANTHROPIC_API_KEY:
        return await _ask_claude(prompt, system=system, max_tokens=max_tokens)
    if GEMINI_API_KEY:
        return await _ask_gemini(prompt, system=system, max_tokens=max_tokens)
    return ai_missing_message()


async def _ask_claude(prompt: str, *, system: str, max_tokens: int) -> str:
    if not ANTHROPIC_API_KEY:
        return ai_missing_message()
    from app.ai_recommendation.providers.anthropic_provider import DEFAULT_ANTHROPIC_MODEL, AnthropicProvider

    provider = AnthropicProvider(
        api_key=ANTHROPIC_API_KEY,
        model=os.getenv("ANTHROPIC_MODEL", "").strip() or DEFAULT_ANTHROPIC_MODEL,
    )
    response = await provider.complete(prompt, system=system, max_tokens=max_tokens)
    if response.ok:
        return response.text
    return f"AI error: {response.error_type}: {response.error_message}"


async def _ask_grok(prompt: str, *, system: str, max_tokens: int) -> str:
    if not GROK_API_KEY:
        return ai_missing_message()
    try:
        headers = {
            "Authorization": f"Bearer {GROK_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": os.getenv("GROK_MODEL", "").strip() or DEFAULT_GROK_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        async with aiohttp.ClientSession(headers=headers) as session:  # noqa: SIM117
            async with session.post(
                "https://api.x.ai/v1/chat/completions",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    message = None
                    if isinstance(data, dict):
                        error = data.get("error")
                        if isinstance(error, dict):
                            message = error.get("message")
                        elif isinstance(error, str):
                            message = error
                    return f"AI error: {message or resp.status}"
                if not isinstance(data, dict):
                    return f"AI error: unexpected response type {type(data).__name__}"
                return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error("Grok API error: %r", e, exc_info=True)
        return f"AI error: {type(e).__name__}: {e}" if str(e) else f"AI error: {type(e).__name__}"


async def _ask_groq(prompt: str, *, system: str, max_tokens: int) -> str:
    if not GROQ_API_KEY:
        return ai_missing_message()
    proxy_url = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or None
    try:
        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": os.getenv("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        async with aiohttp.ClientSession(headers=headers) as session:  # noqa: SIM117
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=60),
                proxy=proxy_url,
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    message = None
                    if isinstance(data, dict):
                        error = data.get("error")
                        if isinstance(error, dict):
                            message = error.get("message")
                        elif isinstance(error, str):
                            message = error
                    return f"AI error: {message or resp.status}"
                if not isinstance(data, dict):
                    return f"AI error: unexpected response type {type(data).__name__}"
                return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error("Groq API error: %r", e, exc_info=True)
        return f"AI error: {type(e).__name__}: {e}" if str(e) else f"AI error: {type(e).__name__}"


async def _ask_gemini(prompt: str, *, system: str, max_tokens: int) -> str:
    if not GEMINI_API_KEY:
        return ai_missing_message()
    try:
        headers = {
            "Content-Type": "application/json",
        }
        payload = {
            "contents": [
                {"role": "user", "parts": [{"text": f"{system}\n\n{prompt}"}]},
            ],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": 0.3,
            },
        }
        headers["x-goog-api-key"] = GEMINI_API_KEY
        model = quote(os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL, safe="")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        async with aiohttp.ClientSession(headers=headers) as session:  # noqa: SIM117
            async with session.post(
                url,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                body_text = await resp.text()
                data = _safe_json_loads(body_text)
                if resp.status >= 400:
                    return _gemini_http_error_message(resp.status, data, body_text, resp)
                if not isinstance(data, dict):
                    return f"AI error: unexpected response type {type(data).__name__}"
                candidates = data.get("candidates", [])
                if not candidates:
                    return "AI error: no candidates in response"
                parts = candidates[0].get("content", {}).get("parts", [])
                if not parts:
                    return "AI error: no parts in response"
                return parts[0].get("text", "")
    except TimeoutError as e:
        logger.error("Gemini API timeout: %r", e, exc_info=True)
        return _gemini_timeout_message(e)
    except Exception as e:
        logger.error("Gemini API error: %r", e, exc_info=True)
        return _gemini_exception_message(e)


def _safe_json_loads(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _gemini_http_error_message(status: int, data: object, body_text: str, resp: object | None = None) -> str:
    error_message = _gemini_error_message_from_body(data)
    retry_after = ""
    if resp is not None:
        raw_retry = getattr(resp, "headers", {}).get("Retry-After", "")
        if raw_retry:
            retry_after = f" retry_after={raw_retry}"
    logger.warning(
        "Gemini HTTP error status=%s message=%s%s body=%s",
        status,
        error_message or "unknown",
        retry_after,
        _safe_body_snippet(body_text),
    )

    if status == 401 or status == 403:
        return f"AI error: Gemini API недоступен: проверьте API-ключ или права доступа (HTTP {status})"
    if status == 404:
        return "AI error: Gemini API недоступен: неверная модель или endpoint (HTTP 404)"
    if status == 429:
        return (
            "AI error: Gemini API недоступен: для текущего API-ключа отсутствует доступная квота "
            "или превышен лимит запросов. Проверьте тариф и лимиты Google AI Studio (HTTP 429)"
        )
    if 500 <= status <= 599:
        return f"AI error: Gemini API временно недоступен (HTTP {status})"
    return f"AI error: Gemini API error (HTTP {status})"


def _gemini_error_message_from_body(data: object) -> str:
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str):
                return message
        if isinstance(error, str):
            return error
    return ""


def _safe_body_snippet(body_text: str, limit: int = 500) -> str:
    snippet = body_text
    if GEMINI_API_KEY:
        snippet = snippet.replace(GEMINI_API_KEY, "<redacted>")
    return snippet[:limit]


def _gemini_timeout_message(exc: Exception) -> str:
    server_timeout_error = getattr(aiohttp, "ServerTimeoutError", None)
    connection_timeout_error = getattr(aiohttp, "ConnectionTimeoutError", None)
    if connection_timeout_error is not None and isinstance(exc, connection_timeout_error):
        return "AI error: Gemini connection timeout"
    if server_timeout_error is not None and isinstance(exc, server_timeout_error):
        return "AI error: Gemini read timeout"
    return "AI error: Gemini request timeout"


def _gemini_exception_message(exc: Exception) -> str:
    server_timeout_error = getattr(aiohttp, "ServerTimeoutError", None)
    connection_timeout_error = getattr(aiohttp, "ConnectionTimeoutError", None)
    if connection_timeout_error is not None and isinstance(exc, connection_timeout_error):
        return "AI error: Gemini connection timeout"
    if server_timeout_error is not None and isinstance(exc, server_timeout_error):
        return "AI error: Gemini read timeout"
    if isinstance(exc, aiohttp.ClientConnectorCertificateError):
        return "AI error: Gemini SSL/TLS error"
    if isinstance(exc, aiohttp.ClientSSLError):
        return "AI error: Gemini SSL/TLS error"
    if isinstance(exc, ssl.SSLError):
        return "AI error: Gemini SSL/TLS error"
    if isinstance(exc, aiohttp.ClientConnectorError):
        return "AI error: Gemini connection error"
    if isinstance(exc, TimeoutError):
        return "AI error: Gemini request timeout"
    return f"AI error: {type(exc).__name__}: {exc}" if str(exc) else f"AI error: {type(exc).__name__}"
