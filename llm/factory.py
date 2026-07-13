"""Build LLM providers from config, with an automatic fallback chain.

:func:`build_llm` returns a :class:`FallbackLLM` that tries the configured
primary provider first, then each provider in ``llm.fallback_order`` if a call
raises. This keeps the rest of the app provider-agnostic.
"""

from __future__ import annotations

from typing import Optional, Type, TypeVar

from pydantic import BaseModel

from auto.config import Settings, get_settings
from auto.llm.base import LLMError, LLMProvider
from auto.logging_config import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


def _construct(provider: str, settings: Settings) -> LLMProvider:
    """Instantiate a single provider by name (raises LLMError on failure)."""
    cfg = settings.config.llm
    secrets = settings.secrets

    if provider == "gemini":
        from auto.llm.gemini_provider import GeminiProvider

        return GeminiProvider(
            api_key=secrets.gemini_api_key or "",
            model=cfg.gemini.model,
            temperature=cfg.gemini.temperature,
        )
    if provider == "ollama":
        from auto.llm.ollama_provider import OllamaProvider

        return OllamaProvider(
            model=cfg.ollama.model,
            base_url=cfg.ollama.base_url,
            temperature=cfg.ollama.temperature,
        )
    if provider == "anthropic":
        from auto.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=secrets.anthropic_api_key or "",
            model=cfg.anthropic.model,
            temperature=cfg.anthropic.temperature,
        )
    if provider == "openai":
        from auto.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=secrets.openai_api_key or "",
            model=cfg.openai.model,
            temperature=cfg.openai.temperature,
        )
    if provider == "grok":
        from auto.llm.grok_provider import GrokProvider

        return GrokProvider(
            api_key=secrets.grok_api_key or "",
            model=cfg.grok.model,
            temperature=cfg.grok.temperature,
            base_url=cfg.grok.base_url,
        )

    raise LLMError(f"Unknown LLM provider: {provider!r}")


class FallbackLLM(LLMProvider):
    """Wraps an ordered list of providers; first success wins."""

    name = "fallback"

    def __init__(self, providers: list[LLMProvider]) -> None:
        if not providers:
            raise LLMError("No usable LLM providers could be constructed.")
        # model/temperature are taken from the primary provider for display.
        super().__init__(
            model=providers[0].model, temperature=providers[0].temperature
        )
        self.providers = providers

    @property
    def primary(self) -> LLMProvider:
        return self.providers[0]

    def complete(self, prompt, system=None, temperature=None) -> str:
        return self._run("complete", prompt, system=system, temperature=temperature)

    def complete_json(self, prompt, schema, system=None, temperature=None):
        return self._run(
            "complete_json", prompt, schema, system=system, temperature=temperature
        )

    def _run(self, method: str, *args, **kwargs):
        last_error: Optional[Exception] = None
        for provider in self.providers:
            try:
                return getattr(provider, method)(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 — try the next provider
                last_error = exc
                logger.warning(
                    "Provider '%s' failed (%s); trying next fallback.",
                    provider.name,
                    exc,
                )
        raise LLMError(f"All LLM providers failed. Last error: {last_error}")


def build_llm(settings: Optional[Settings] = None) -> LLMProvider:
    """Construct the active provider + fallback chain from settings."""
    settings = settings or get_settings()
    cfg = settings.config.llm

    # Primary first, then any others in fallback_order (de-duplicated).
    order: list[str] = [cfg.provider]
    for name in cfg.fallback_order:
        if name not in order:
            order.append(name)

    providers: list[LLMProvider] = []
    for name in order:
        try:
            providers.append(_construct(name, settings))
            logger.debug("Initialised LLM provider: %s", name)
        except LLMError as exc:
            logger.debug("Skipping provider '%s': %s", name, exc)

    if not providers:
        raise LLMError(
            "Could not initialise any LLM provider. Check your API keys in "
            ".env and the 'llm' section of config.yaml."
        )

    if len(providers) == 1:
        return providers[0]
    return FallbackLLM(providers)
