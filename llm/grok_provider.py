"""Grok (xAI) provider (fallback).

xAI is OpenAI-API-compatible, so this is a thin subclass of
:class:`OpenAIProvider` with a different default ``base_url``.
"""

from __future__ import annotations

from auto.llm.openai_provider import OpenAIProvider


class GrokProvider(OpenAIProvider):
    name = "grok"

    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float = 0.2,
        base_url: str = "https://api.x.ai/v1",
    ) -> None:
        super().__init__(
            api_key=api_key,
            model=model,
            temperature=temperature,
            base_url=base_url,
        )
