"""OpenAI provider (fallback).

Also reused by the Grok provider, since xAI exposes an OpenAI-compatible API
(just a different ``base_url`` + key). Uses JSON response-format for structured
output.
"""

from __future__ import annotations

from typing import Optional, Type, TypeVar

from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from auto.llm.base import LLMProvider, LLMError
from auto.logging_config import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float = 0.2,
        base_url: Optional[str] = None,
    ) -> None:
        super().__init__(model=model, temperature=temperature)
        if not api_key:
            raise LLMError(f"API key for {self.name} is not set.")
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "openai is not installed. Run: pip install openai"
            ) from exc
        self.client = OpenAI(api_key=api_key, base_url=base_url)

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
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature if temperature is None else temperature,
        )
        return (resp.choices[0].message.content or "").strip()

    def complete_json(
        self,
        prompt: str,
        schema: Type[T],
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> T:
        import json

        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"{prompt}\n\nReturn JSON matching this schema:\n{schema_json}"
                ),
            }
        )
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature if temperature is None else temperature,
            response_format={"type": "json_object"},
        )
        return self._parse_json(resp.choices[0].message.content or "", schema)
