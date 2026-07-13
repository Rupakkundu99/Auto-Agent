"""Ollama provider — optional local models (no API key needed).

Talks to the Ollama HTTP API directly (``/api/chat``) so no extra SDK is
required. Uses Ollama's ``format`` parameter for JSON-mode structured output.
"""

from __future__ import annotations

import json
from typing import Optional, Type, TypeVar

import requests
from pydantic import BaseModel

from auto.llm.base import LLMError, LLMProvider
from auto.logging_config import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        temperature: float = 0.2,
    ) -> None:
        super().__init__(model=model, temperature=temperature)
        self.base_url = base_url.rstrip("/")

    def _chat(
        self,
        prompt: str,
        system: Optional[str],
        temperature: Optional[float],
        json_mode: bool = False,
    ) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.temperature
                if temperature is None
                else temperature
            },
        }
        if json_mode:
            payload["format"] = "json"

        try:
            resp = requests.post(
                f"{self.base_url}/api/chat", json=payload, timeout=300
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LLMError(
                f"Ollama request failed ({self.base_url}): {exc}. "
                "Is `ollama serve` running and the model pulled?"
            ) from exc

        data = resp.json()
        return (data.get("message", {}).get("content") or "").strip()

    def complete(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        return self._chat(prompt, system, temperature)

    def complete_json(
        self,
        prompt: str,
        schema: Type[T],
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> T:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        json_prompt = (
            f"{prompt}\n\nReturn JSON conforming to this schema:\n{schema_json}"
        )
        raw = self._chat(json_prompt, system, temperature, json_mode=True)
        return self._parse_json(raw, schema)
