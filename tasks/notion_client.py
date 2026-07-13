"""Notion backend (official API).

Creates a page in a target database. To stay compatible with any database
schema, only the *title* property is required (its name is configurable via
``NOTION_TITLE_PROPERTY``). Description / due date / priority are written
best-effort: as page content (description) and as properties *if* the database
happens to define matching ones named "Due"/"Priority"/"Status".
"""

from __future__ import annotations

import requests

from auto.logging_config import get_logger
from auto.storage.models import ActionItem
from auto.tasks.base import TaskBackend, TaskBackendError

logger = get_logger(__name__)

_API_URL = "https://api.notion.com/v1/pages"
_NOTION_VERSION = "2022-06-28"


class NotionBackend(TaskBackend):
    name = "notion"

    def __init__(
        self,
        api_key: str,
        database_id: str,
        title_property: str = "Name",
    ) -> None:
        if not api_key or not database_id:
            raise TaskBackendError(
                "NOTION_API_KEY and NOTION_DATABASE_ID must be set (.env)."
            )
        self.api_key = api_key
        self.database_id = database_id
        self.title_property = title_property

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Notion-Version": _NOTION_VERSION,
            "Content-Type": "application/json",
        }

    def create_task(self, item: ActionItem) -> str:
        properties: dict = {
            self.title_property: {
                "title": [{"text": {"content": item.title}}]
            }
        }
        if item.due_date:
            properties["Due"] = {"date": {"start": item.due_date}}
        properties["Priority"] = {
            "select": {"name": item.priority.value.capitalize()}
        }
        properties["Status"] = {
            "select": {"name": item.status.value.capitalize()}
        }

        children = []
        if item.description:
            children.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [
                            {"text": {"content": item.description}}
                        ]
                    },
                }
            )

        payload = {
            "parent": {"database_id": self.database_id},
            "properties": properties,
        }
        if children:
            payload["children"] = children

        resp = requests.post(
            _API_URL, json=payload, headers=self._headers(), timeout=30
        )
        if resp.status_code >= 400:
            # Retry with only the title property — handles databases that lack
            # the optional Due/Priority/Status columns.
            logger.warning(
                "Notion create failed (%s): %s. Retrying with title only.",
                resp.status_code,
                resp.text[:300],
            )
            minimal = {
                "parent": {"database_id": self.database_id},
                "properties": {
                    self.title_property: {
                        "title": [{"text": {"content": item.title}}]
                    }
                },
            }
            if children:
                minimal["children"] = children
            resp = requests.post(
                _API_URL, json=minimal, headers=self._headers(), timeout=30
            )

        if resp.status_code >= 400:
            raise TaskBackendError(
                f"Notion API error {resp.status_code}: {resp.text[:300]}"
            )

        page_id = str(resp.json().get("id", ""))
        logger.info("Created Notion page %s: %s", page_id, item.title)
        return page_id
