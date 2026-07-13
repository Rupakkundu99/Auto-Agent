"""Google Gemini provider — the DEFAULT backend.

Uses the modern ``google-genai`` SDK and Gemini's *native* structured output
(``response_schema``) for reliable Pydantic parsing.
"""

from __future__ import annotations

from typing import Optional, Type, TypeVar

from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from auto.llm.base import LLMError, LLMProvider
from auto.logging_config import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, temperature: float = 0.2) -> None:
        super().__init__(model=model, temperature=temperature)
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set.")
        try:
            from google import genai  # imported lazily so the dep is optional
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "google-genai is not installed. Run: pip install google-genai"
            ) from exc

        self._genai = genai
        self.client = genai.Client(api_key=api_key)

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
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self.temperature if temperature is None else temperature,
        )
        resp = self.client.models.generate_content(
            model=self.model, contents=prompt, config=config
        )
        return (resp.text or "").strip()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=20),
    )
    def complete_json(
        self,
        prompt: str,
        schema: Type[T],
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> T:
        from typing import Any
        from google.genai import types

        # Build schema dict from Pydantic model
        if hasattr(schema, "model_json_schema"):
            schema_dict = schema.model_json_schema()
        else:
            schema_dict = schema.schema()

        # Clean schema to remove "additionalProperties" and capitalize types to satisfy the SDK
        def clean_schema(d: Any) -> Any:
            if isinstance(d, dict):
                cleaned = {}
                for k, v in d.items():
                    if k == "additionalProperties":
                        continue
                    if k == "type" and isinstance(v, str):
                        v_upper = v.upper()
                        if v_upper in ("OBJECT", "ARRAY", "STRING", "INTEGER", "NUMBER", "BOOLEAN"):
                            v = v_upper
                    cleaned[k] = clean_schema(v)
                return cleaned
            elif isinstance(d, list):
                return [clean_schema(x) for x in d]
            return d

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self.temperature if temperature is None else temperature,
            response_mime_type="application/json",
            response_schema=clean_schema(schema_dict),
        )
        resp = self.client.models.generate_content(
            model=self.model, contents=prompt, config=config
        )

        # The SDK parses into the schema for us when possible.
        parsed = getattr(resp, "parsed", None)
        if isinstance(parsed, schema):
            return parsed

        # Fall back to manual parsing of the raw text.
        return self._parse_json(resp.text or "", schema)
