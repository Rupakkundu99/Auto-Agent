"""Anthropic Claude provider (fallback).

Structured output uses the base-class strategy (schema injected into the
prompt + JSON parsing), which is reliable with Claude when asked for JSON only.
"""

from __future__ import annotations

from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from auto.llm.base import LLMError, LLMProvider
from auto.logging_config import get_logger

logger = get_logger(__name__)


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(
        self, api_key: str, model: str, temperature: float = 0.2
    ) -> None:
        super().__init__(model=model, temperature=temperature)
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set.")
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "anthropic is not installed. Run: pip install anthropic"
            ) from exc
        self.client = anthropic.Anthropic(api_key=api_key)

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=20),
    )
    def complete(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        message = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            temperature=self.temperature if temperature is None else temperature,
            system=system or "",
            messages=[{"role": "user", "content": prompt}],
        )
        parts = [block.text for block in message.content if block.type == "text"]
        return "".join(parts).strip()
