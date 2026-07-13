"""Abstract LLM provider interface + shared helpers.

Every provider implements :meth:`complete` (free-form text). Structured output
(:meth:`complete_json`) has a default implementation that injects the JSON
schema into the prompt and parses the response — providers with *native*
structured output (e.g. Gemini) override it for higher reliability.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from auto.logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Raised when an LLM call fails irrecoverably."""


class LLMProvider(ABC):
    """Common interface for all LLM backends."""

    #: Human-readable provider name (e.g. "gemini").
    name: str = "base"

    def __init__(self, model: str, temperature: float = 0.2) -> None:
        self.model = model
        self.temperature = temperature

    # ------------------------------------------------------------------ #
    # Required: free-form completion
    # ------------------------------------------------------------------ #
    @abstractmethod
    def complete(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Return the model's text response to ``prompt``."""

    # ------------------------------------------------------------------ #
    # Structured (JSON) completion — generic default implementation
    # ------------------------------------------------------------------ #
    def complete_json(
        self,
        prompt: str,
        schema: Type[T],
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> T:
        """Return a validated ``schema`` instance.

        Default strategy: append the JSON schema to the prompt, ask for JSON
        only, then extract & validate. Override for native structured output.
        """
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        json_prompt = (
            f"{prompt}\n\n"
            "Respond with a SINGLE valid JSON object and nothing else "
            "(no markdown, no code fences, no commentary). "
            "It MUST conform to this JSON Schema:\n"
            f"{schema_json}"
        )
        raw = self.complete(json_prompt, system=system, temperature=temperature)
        return self._parse_json(raw, schema)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _parse_json(raw: str, schema: Type[T]) -> T:
        """Extract a JSON object from ``raw`` text and validate it."""
        text = raw.strip()

        # Strip ```json ... ``` fences if present.
        fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
        if fence:
            text = fence.group(1).strip()

        # Fall back to the first {...} block if there's leading prose.
        if not text.startswith("{"):
            brace = re.search(r"\{.*\}", text, re.DOTALL)
            if brace:
                text = brace.group(0)

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(
                f"Model did not return valid JSON: {exc}\n---\n{raw[:500]}"
            ) from exc

        try:
            return schema.model_validate(data)
        except ValidationError as exc:
            raise LLMError(f"JSON did not match schema: {exc}") from exc
