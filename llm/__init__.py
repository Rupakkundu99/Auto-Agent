"""Pluggable LLM providers (Gemini default; Ollama / others optional)."""

from auto.llm.base import LLMError, LLMProvider
from auto.llm.factory import build_llm

__all__ = ["LLMProvider", "LLMError", "build_llm"]
