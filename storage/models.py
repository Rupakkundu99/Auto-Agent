"""Pydantic models shared across the app.

These double as *structured-output schemas* for the LLM: the email/scrape
prompts ask the model to return JSON matching ``EmailAnalysis`` /
``ScrapeExtraction`` so parsing is reliable.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class TaskStatus(str, Enum):
    todo = "todo"
    in_progress = "in progress"
    done = "done"


# --------------------------------------------------------------------------- #
# Tasks
# --------------------------------------------------------------------------- #
class ActionItem(BaseModel):
    """A single actionable task extracted from a source (email, page, ...)."""

    title: str = Field(description="Short, imperative task title.")
    description: str = Field(
        default="", description="Optional extra detail / context."
    )
    due_date: Optional[str] = Field(
        default=None,
        description="Due date in ISO format (YYYY-MM-DD) if one is mentioned.",
    )
    priority: Priority = Field(default=Priority.medium)
    status: TaskStatus = Field(default=TaskStatus.todo)


# --------------------------------------------------------------------------- #
# Email analysis (LLM structured output)
# --------------------------------------------------------------------------- #
class EmailAnalysis(BaseModel):
    """LLM output for a single email."""

    summary: str = Field(description="Concise 1-3 sentence summary.")
    action_items: list[ActionItem] = Field(
        default_factory=list,
        description="Tasks the recipient should act on. Empty if none.",
    )


# --------------------------------------------------------------------------- #
# Scraping (LLM structured output)
# --------------------------------------------------------------------------- #
class ScrapeExtraction(BaseModel):
    """LLM output for a scraped page."""

    summary: str = Field(description="Summary of the extracted content.")
    items: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Structured rows extracted per the user's instructions.",
    )


# --------------------------------------------------------------------------- #
# Plain data containers (not LLM schemas)
# --------------------------------------------------------------------------- #
class EmailMessage(BaseModel):
    """A fetched email message (raw, pre-analysis)."""

    uid: str
    sender: str
    subject: str
    date: Optional[str] = None
    body: str = ""
