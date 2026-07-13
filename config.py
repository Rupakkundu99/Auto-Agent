"""Configuration loading.

Non-secret settings come from ``config.yaml`` (validated with Pydantic).
Secrets come from environment variables / ``.env``. The two are merged into a
single :class:`Settings` object that the rest of the app consumes.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Repository root (same level as this file in flat layout: auto/config.py -> root).
ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.yaml"


# --------------------------------------------------------------------------- #
# YAML-backed configuration sections
# --------------------------------------------------------------------------- #
class GeminiConfig(BaseModel):
    model: str = "gemini-2.5-flash"
    temperature: float = 0.2


class OllamaConfig(BaseModel):
    model: str = "llama3.1"
    base_url: str = "http://localhost:11434"
    temperature: float = 0.2


class AnthropicConfig(BaseModel):
    model: str = "claude-sonnet-4-6"
    temperature: float = 0.2


class OpenAIConfig(BaseModel):
    model: str = "gpt-4o-mini"
    temperature: float = 0.2


class GrokConfig(BaseModel):
    model: str = "grok-2-latest"
    base_url: str = "https://api.x.ai/v1"
    temperature: float = 0.2


class LLMConfig(BaseModel):
    provider: str = "gemini"
    fallback_order: list[str] = Field(default_factory=lambda: ["gemini"])
    gemini: GeminiConfig = Field(default_factory=GeminiConfig)
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    anthropic: AnthropicConfig = Field(default_factory=AnthropicConfig)
    openai: OpenAIConfig = Field(default_factory=OpenAIConfig)
    grok: GrokConfig = Field(default_factory=GrokConfig)


class EmailConfig(BaseModel):
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    default_limit: int = 10
    unread_only: bool = True
    mark_seen: bool = False


class TasksConfig(BaseModel):
    backend: str = "todoist"  # todoist | notion | both | none
    default_priority: str = "medium"


class ScrapingConfig(BaseModel):
    headless: bool = True
    min_delay_seconds: float = 2.0
    max_delay_seconds: float = 5.0
    timeout_seconds: int = 30
    max_content_chars: int = 16000
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )


class StorageConfig(BaseModel):
    database_path: str = "data/auto.db"
    csv_dir: str = "data/exports"


class LoggingConfig(BaseModel):
    level: str = "INFO"
    file: str = "logs/auto.log"


class AppConfig(BaseModel):
    """Root of the YAML configuration tree."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    tasks: TasksConfig = Field(default_factory=TasksConfig)
    scraping: ScrapingConfig = Field(default_factory=ScrapingConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


# --------------------------------------------------------------------------- #
# Secrets (environment / .env)
# --------------------------------------------------------------------------- #
class Secrets(BaseModel):
    """Sensitive values pulled from the environment."""

    gemini_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    grok_api_key: Optional[str] = None

    gmail_address: Optional[str] = None
    gmail_app_password: Optional[str] = None

    todoist_api_token: Optional[str] = None

    notion_api_key: Optional[str] = None
    notion_database_id: Optional[str] = None
    notion_title_property: str = "Name"

    @classmethod
    def from_env(cls) -> "Secrets":
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            grok_api_key=os.getenv("GROK_API_KEY"),
            gmail_address=os.getenv("GMAIL_ADDRESS"),
            gmail_app_password=os.getenv("GMAIL_APP_PASSWORD"),
            todoist_api_token=os.getenv("TODOIST_API_TOKEN"),
            notion_api_key=os.getenv("NOTION_API_KEY"),
            notion_database_id=os.getenv("NOTION_DATABASE_ID"),
            notion_title_property=os.getenv("NOTION_TITLE_PROPERTY", "Name"),
        )


class Settings(BaseModel):
    """Everything the app needs: merged YAML config + secrets + paths."""

    config: AppConfig
    secrets: Secrets
    root_dir: Path = ROOT_DIR

    # -- convenience path helpers (absolute, directories auto-created) --------
    def database_path(self) -> Path:
        path = self._abs(self.config.storage.database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def csv_dir(self) -> Path:
        path = self._abs(self.config.storage.csv_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def log_file(self) -> Path:
        path = self._abs(self.config.logging.file)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _abs(self, relative: str) -> Path:
        p = Path(relative)
        return p if p.is_absolute() else self.root_dir / p


def load_config(config_path: Optional[Path] = None) -> AppConfig:
    """Load and validate ``config.yaml`` (falls back to defaults if missing)."""
    path = config_path or DEFAULT_CONFIG_PATH
    if not path.exists():
        return AppConfig()
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    return AppConfig.model_validate(raw)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached, fully-resolved application settings."""
    load_dotenv(ROOT_DIR / ".env")  # no-op if the file is absent
    return Settings(config=load_config(), secrets=Secrets.from_env())
