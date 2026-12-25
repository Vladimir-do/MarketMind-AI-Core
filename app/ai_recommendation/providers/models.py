"""Model defaults shared by the recommendation and legacy AI routes.

Keep API-specific model IDs configurable; verify provider retirement schedules
before releasing. Never silently replace an explicitly configured model ID.
"""

DEFAULT_GROK_MODEL = "grok-4.7"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
