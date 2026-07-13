"""Email processing pipeline.

Fetch -> LLM summarize + extract action items -> push tasks -> persist.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from auto.config import Settings, get_settings
from auto.email_triage.imap_client import GmailIMAPClient
from auto.llm.base import LLMProvider
from auto.llm.factory import build_llm
from auto.logging_config import get_logger
from auto.storage.database import Database
from auto.storage.models import (
    ActionItem,
    EmailAnalysis,
    EmailMessage,
    TaskStatus,
)
from auto.tasks.manager import TaskManager

logger = get_logger(__name__)

EMAIL_SYSTEM_PROMPT = (
    "You are an executive assistant. You read emails and produce a concise "
    "summary plus a list of concrete action items for the recipient. "
    "Only include action items that the recipient must personally act on. "
    "If a due date is mentioned, output it in ISO format (YYYY-MM-DD). "
    "Infer a sensible priority (low/medium/high). Default status is 'todo'."
)

# Body is truncated before sending to keep prompts cheap and within limits.
_MAX_BODY_CHARS = 8000


@dataclass
class ProcessedEmail:
    """Result of analysing one email."""

    email: EmailMessage
    analysis: EmailAnalysis
    created_task_ids: list[int] = field(default_factory=list)
    skipped: bool = False


class EmailProcessor:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm: Optional[LLMProvider] = None,
        db: Optional[Database] = None,
        task_manager: Optional[TaskManager] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or build_llm(self.settings)
        self.db = db or Database(self.settings.database_path())
        self.task_manager = task_manager or TaskManager(self.settings, self.db)

    # ------------------------------------------------------------------ #
    def analyze(self, message: EmailMessage) -> EmailAnalysis:
        """Run the LLM over a single email and return structured analysis."""
        body = message.body[:_MAX_BODY_CHARS]
        prompt = (
            f"From: {message.sender}\n"
            f"Subject: {message.subject}\n"
            f"Date: {message.date}\n\n"
            f"Body:\n{body}"
        )
        return self.llm.complete_json(
            prompt, schema=EmailAnalysis, system=EMAIL_SYSTEM_PROMPT
        )

    # ------------------------------------------------------------------ #
    def process(
        self,
        limit: Optional[int] = None,
        unread_only: Optional[bool] = None,
        mark_in_progress: bool = False,
        push_tasks: bool = True,
        skip_seen: bool = True,
    ) -> list[ProcessedEmail]:
        """Fetch and process a batch of emails."""
        results: list[ProcessedEmail] = []

        with GmailIMAPClient(self.settings) as client:
            messages = client.fetch(limit=limit, unread_only=unread_only)

        for message in messages:
            if skip_seen and self.db.email_already_processed(message.uid):
                logger.info("Skipping already-processed email %s", message.uid)
                continue

            logger.info("Analysing email: %s", message.subject)
            try:
                analysis = self.analyze(message)
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to analyse '%s': %s", message.subject, exc)
                continue

            # Optionally flip extracted tasks to "in progress" as we handle them.
            if mark_in_progress:
                for item in analysis.action_items:
                    item.status = TaskStatus.in_progress

            email_status = (
                TaskStatus.in_progress.value if mark_in_progress else "todo"
            )
            self.db.record_email(
                uid=message.uid,
                sender=message.sender,
                subject=message.subject,
                summary=analysis.summary,
                status=email_status,
            )

            task_ids: list[int] = []
            if push_tasks:
                task_ids = self._create_tasks(message, analysis.action_items)

            results.append(
                ProcessedEmail(
                    email=message, analysis=analysis, created_task_ids=task_ids
                )
            )

        return results

    # ------------------------------------------------------------------ #
    def _create_tasks(
        self, message: EmailMessage, items: list[ActionItem]
    ) -> list[int]:
        task_ids: list[int] = []
        for item in items:
            try:
                task_id = self.task_manager.create_task(
                    item, source="email", source_ref=message.uid
                )
                task_ids.append(task_id)
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to create task '%s': %s", item.title, exc)
        return task_ids
