"""Task manager: routes extracted tasks to the configured backend(s).

The ``tasks.backend`` config value selects where tasks go:
``todoist`` | ``notion`` | ``both`` | ``none``. Every task is *also* recorded
in the local SQLite DB regardless of backend (so ``none`` = local-only).
"""

from __future__ import annotations

from typing import Optional

from auto.config import Settings, get_settings
from auto.logging_config import get_logger
from auto.storage.database import Database
from auto.storage.models import ActionItem
from auto.tasks.base import TaskBackend, TaskBackendError

logger = get_logger(__name__)


class TaskManager:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        db: Optional[Database] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = db or Database(self.settings.database_path())
        self.backends: list[TaskBackend] = self._build_backends()

    def _build_backends(self) -> list[TaskBackend]:
        choice = self.settings.config.tasks.backend.lower()
        secrets = self.settings.secrets
        backends: list[TaskBackend] = []

        if choice in ("todoist", "both"):
            try:
                from auto.tasks.todoist_client import TodoistBackend

                backends.append(TodoistBackend(secrets.todoist_api_token or ""))
            except TaskBackendError as exc:
                logger.warning("Todoist disabled: %s", exc)

        if choice in ("notion", "both"):
            try:
                from auto.tasks.notion_client import NotionBackend

                backends.append(
                    NotionBackend(
                        api_key=secrets.notion_api_key or "",
                        database_id=secrets.notion_database_id or "",
                        title_property=secrets.notion_title_property,
                    )
                )
            except TaskBackendError as exc:
                logger.warning("Notion disabled: %s", exc)

        if choice == "none":
            logger.info("Task backend set to 'none' — tasks stored locally only.")

        return backends

    def create_task(
        self, item: ActionItem, *, source: str, source_ref: str
    ) -> int:
        """Push ``item`` to every configured backend; always record locally.

        Returns the local SQLite task id.
        """
        external_id: Optional[str] = None
        used_backend = "local"

        for backend in self.backends:
            try:
                external_id = backend.create_task(item)
                used_backend = backend.name
            except TaskBackendError as exc:
                logger.error("Backend '%s' failed: %s", backend.name, exc)

        return self.db.record_task(
            item,
            source=source,
            source_ref=source_ref,
            backend=used_backend,
            external_id=external_id,
        )
