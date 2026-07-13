"""Abstract task-backend interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from auto.storage.models import ActionItem


class TaskBackendError(Exception):
    """Raised when a task backend call fails."""


class TaskBackend(ABC):
    """A destination for extracted tasks (Todoist, Notion, ...)."""

    name: str = "base"

    @abstractmethod
    def create_task(self, item: ActionItem) -> str:
        """Create the task remotely and return its external id."""
