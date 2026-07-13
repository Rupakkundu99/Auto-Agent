"""Todoist backend (official REST API v2)."""

from __future__ import annotations

import requests

from auto.logging_config import get_logger
from auto.storage.models import ActionItem, Priority
from auto.tasks.base import TaskBackend, TaskBackendError

logger = get_logger(__name__)

_API_URL = "https://api.todoist.com/api/v1/tasks"

# Todoist priority: 4 = highest ... 1 = lowest.
_PRIORITY_MAP = {Priority.high: 4, Priority.medium: 3, Priority.low: 1}


class TodoistBackend(TaskBackend):
    name = "todoist"

    def __init__(self, api_token: str) -> None:
        if not api_token:
            raise TaskBackendError(
                "TODOIST_API_TOKEN is not set (.env)."
            )
        self.api_token = api_token

    def create_task(self, item: ActionItem) -> str:
        payload: dict = {
            "content": item.title,
            "priority": _PRIORITY_MAP.get(item.priority, 3),
        }
        if item.description:
            payload["description"] = item.description
        if item.due_date:
            payload["due_date"] = item.due_date  # YYYY-MM-DD

        try:
            resp = requests.post(
                _API_URL,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_token}"},
                timeout=30,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise TaskBackendError(f"Todoist API error: {exc}") from exc

        task_id = str(resp.json().get("id", ""))
        logger.info("Created Todoist task %s: %s", task_id, item.title)
        return task_id
