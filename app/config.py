from __future__ import annotations

import json

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_MODEL_ALIASES: dict[str, str] = {
    "gpt-4o": "openai/gpt-4o",
    "gpt-4o-mini": "openai/gpt-4o-mini",
    "gpt-3.5-turbo": "openai/gpt-3.5-turbo",
    "gemini-pro": "gemini/gemini-pro",
    "gemini-1.5-pro": "gemini/gemini-1.5-pro-latest",
    "gemini-2.0-flash": "gemini/gemini-2.0-flash",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LLM_PROXY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_keys: str = Field(default="", description="Comma-separated API keys")

    default_provider: str = Field(default="openai", description="Default provider prefix")
    model_aliases_json: str | None = Field(default=None, description="JSON mapping of aliases")

    openai_api_base: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_BASE", "LLM_PROXY_OPENAI_API_BASE"),
        description="Override OpenAI-compatible API base URL (e.g. for custom endpoints).",
    )
    gemini_api_base: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_BASE", "LLM_PROXY_GEMINI_API_BASE"),
        description="Override Gemini API base URL (e.g. for custom endpoints).",
    )

    backend_openai_api_type: str = Field(
        default="chat_completions",
        validation_alias=AliasChoices("BACKEND_OPENAI_API_TYPE", "LLM_PROXY_BACKEND_OPENAI_API_TYPE"),
        description='Backend API type for OpenAI provider: "chat_completions" or "responses".',
    )
    backend_gemini_api_type: str = Field(
        default="chat_completions",
        validation_alias=AliasChoices("BACKEND_GEMINI_API_TYPE", "LLM_PROXY_BACKEND_GEMINI_API_TYPE"),
        description='Backend API type for Gemini provider: "chat_completions" or "responses".',
    )

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    log_level: str = Field(default="info", description="Log level: debug, info, warning, error")
    cors_allow_origins: str = Field(default="*", description="Comma-separated origins or '*'")
    suppress_pydantic_serializer_warnings: bool = Field(
        default=True,
        description="Suppress noisy Pydantic v2 serializer warnings from some third-party response objects.",
    )
    patch_litellm_responses_usage_rewrite: bool = Field(
        default=True,
        description="Patch LiteLLM logging to avoid rewriting Responses API usage into chat usage (prevents Pydantic warnings).",
    )
    strip_temperature: bool = Field(
        default=True,
        description="Strip `temperature` from upstream LiteLLM payloads for backend compatibility (env: LLM_PROXY_STRIP_TEMPERATURE).",
    )

    def get_api_keys(self) -> list[str]:
        keys = [k.strip() for k in self.api_keys.split(",") if k.strip()]
        return keys

    def get_model_aliases(self) -> dict[str, str]:
        raw = self.model_aliases_json
        if not raw:
            return dict(DEFAULT_MODEL_ALIASES)
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return dict(DEFAULT_MODEL_ALIASES)
        if not isinstance(parsed, dict):
            return dict(DEFAULT_MODEL_ALIASES)
        aliases: dict[str, str] = {}
        for k, v in parsed.items():
            if isinstance(k, str) and isinstance(v, str) and k and v:
                aliases[k] = v
        return aliases or dict(DEFAULT_MODEL_ALIASES)

    def get_cors_allow_origins(self) -> list[str]:
        value = self.cors_allow_origins.strip()
        if value == "*":
            return ["*"]
        return [o.strip() for o in value.split(",") if o.strip()]

    def get_backend_api_type(self, provider: str) -> str:
        normalized = provider.strip().lower()
        if normalized == "openai":
            value = self.backend_openai_api_type
        elif normalized == "gemini":
            value = self.backend_gemini_api_type
        else:
            value = "chat_completions"

        value = (value or "chat_completions").strip().lower()
        if value not in ("chat_completions", "responses"):
            return "chat_completions"
        return value

    def is_debug_enabled(self) -> bool:
        """Returns True if log level is debug"""
        return self.log_level.strip().lower() == "debug"


def get_settings() -> Settings:
    return Settings()
