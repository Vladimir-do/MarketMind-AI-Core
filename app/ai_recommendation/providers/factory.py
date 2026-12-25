"""Provider factory — creates providers from config or explicit parameters."""

from __future__ import annotations

import enum
import logging
import os

from app.ai_recommendation.provider import AIResponse
from app.ai_recommendation.providers.anthropic_provider import DEFAULT_ANTHROPIC_MODEL, AnthropicProvider
from app.ai_recommendation.providers.base import BaseAIProvider
from app.ai_recommendation.providers.models import DEFAULT_GEMINI_MODEL, DEFAULT_GROK_MODEL, DEFAULT_GROQ_MODEL
from app.ai_recommendation.providers.ollama_provider import OllamaProvider
from app.ai_recommendation.providers.openai_compatible import OpenAICompatibleProvider
from app.config import ai_requests_enabled

logger = logging.getLogger(__name__)


class ProviderType(enum.Enum):
    openai = "openai"
    deepseek = "deepseek"
    mimo = "mimo"
    ollama = "ollama"
    claude = "claude"
    grok = "grok"
    gemini = "gemini"
    groq = "groq"


_PROVIDER_MODELS: dict[ProviderType, str] = {
    ProviderType.openai: "gpt-4o-mini",
    ProviderType.deepseek: "deepseek-chat",
    ProviderType.mimo: "mimo-auto",
    ProviderType.ollama: "llama3",
    ProviderType.claude: DEFAULT_ANTHROPIC_MODEL,
    ProviderType.grok: DEFAULT_GROK_MODEL,
    ProviderType.gemini: DEFAULT_GEMINI_MODEL,
    ProviderType.groq: DEFAULT_GROQ_MODEL,
}

_PROVIDER_KEYS: dict[ProviderType, str] = {
    ProviderType.openai: "OPENAI_API_KEY",
    ProviderType.deepseek: "DEEPSEEK_API_KEY",
    ProviderType.mimo: "MIMO_API_KEY",
    ProviderType.claude: "ANTHROPIC_API_KEY",
    ProviderType.grok: "GROK_API_KEY",
    ProviderType.gemini: "GEMINI_API_KEY",
    ProviderType.groq: "GROQ_API_KEY",
}

_PROVIDER_BASE_URLS: dict[ProviderType, str] = {
    ProviderType.grok: "https://api.x.ai/v1",
    ProviderType.gemini: "https://generativelanguage.googleapis.com/v1beta/openai",
    ProviderType.groq: "https://api.groq.com/openai/v1",
}


def create_provider(provider_type: ProviderType, **kwargs) -> BaseAIProvider:
    """Create a provider by type.  Keyword args override defaults."""
    if provider_type is ProviderType.claude:
        api_key = kwargs.get("api_key", "") or os.getenv("ANTHROPIC_API_KEY", "")
        return AnthropicProvider(
            api_key=api_key,
            model=kwargs.get("model", _PROVIDER_MODELS[ProviderType.claude]),
            base_url=kwargs.get("base_url", "https://api.anthropic.com"),
            timeout=kwargs.get("timeout", 60.0),
        )

    if provider_type is ProviderType.ollama:
        return OllamaProvider(
            model=kwargs.get("model", _PROVIDER_MODELS[ProviderType.ollama]),
            base_url=kwargs.get("base_url", os.getenv("OLLAMA_BASE_URL", "")),
            timeout=kwargs.get("timeout", 120.0),
        )

    # OpenAI-compatible: openai, deepseek, mimo, grok, gemini, groq
    api_key = kwargs.get("api_key", "")
    if not api_key:
        env_key = _PROVIDER_KEYS.get(provider_type, "")
        api_key = os.getenv(env_key, "") if env_key else ""

    return OpenAICompatibleProvider(
        api_key=api_key,
        model=kwargs.get("model", _PROVIDER_MODELS.get(provider_type, "")),
        base_url=kwargs.get("base_url", _PROVIDER_BASE_URLS.get(provider_type, "")),
        provider_label=provider_type.value,
        timeout=kwargs.get("timeout", 60.0),
    )


class _DisabledProvider(BaseAIProvider):
    """No network requests, including callers that skip is_available()."""

    def name(self) -> str:
        return "disabled"

    async def complete(
        self, prompt: str, system: str = "", max_tokens: int = 2048, temperature: float = 0.3
    ) -> AIResponse:
        return AIResponse(
            text="", model="", error_type="AI_DISABLED", error_message="Set AI_ENABLED=1 to enable configured AI"
        )


def create_configured_provider() -> BaseAIProvider:
    """Create the configured provider only when AI is explicitly enabled."""
    if not ai_requests_enabled():
        return _DisabledProvider()
    # Default must match app.config.AI_PROVIDER's default ("grok") -- this
    # reads os.environ directly (rather than importing app.config.AI_PROVIDER)
    # so it stays responsive to env vars set after app.config was imported.
    raw = os.getenv("AI_PROVIDER", "grok").strip().lower()
    try:
        ptype = ProviderType(raw)
    except ValueError:
        logger.warning("Unknown AI_PROVIDER=%s, falling back to ollama", raw)
        ptype = ProviderType.ollama

    model_env_map: dict[str, str] = {
        "openai": "OPENAI_MODEL",
        "deepseek": "DEEPSEEK_MODEL",
        "mimo": "MIMO_MODEL",
        "ollama": "OLLAMA_MODEL",
        "claude": "ANTHROPIC_MODEL",
        "grok": "GROK_MODEL",
        "gemini": "GEMINI_MODEL",
        "groq": "GROQ_MODEL",
    }
    model_env = model_env_map.get(ptype.value, "")
    model = os.getenv(model_env, "").strip() if model_env else ""

    kwargs: dict[str, object] = {}
    if model:
        kwargs["model"] = model

    return create_provider(ptype, **kwargs)
