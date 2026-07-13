"""Gmail IMAP client.

Connects with an app password and fetches recent / unread messages, returning
clean :class:`EmailMessage` objects (plain-text body, decoded headers).

Note: this module deliberately imports the *standard library* ``email`` package
(``email.message``, ``email.header``). Because Python 3 uses absolute imports,
that resolves to the stdlib even though this sub-package is also named ``email``.
"""

from __future__ import annotations

import email as std_email
import imaplib
from email.header import decode_header, make_header
from email.message import Message
from typing import Optional

from auto.config import Settings, get_settings
from auto.logging_config import get_logger
from auto.storage.models import EmailMessage

logger = get_logger(__name__)


class GmailIMAPClient:
    """Minimal IMAP reader tailored for Gmail."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._conn: Optional[imaplib.IMAP4_SSL] = None

    # ------------------------------------------------------------------ #
    # Connection lifecycle (also usable as a context manager)
    # ------------------------------------------------------------------ #
    def connect(self) -> None:
        cfg = self.settings.config.email
        secrets = self.settings.secrets
        if not secrets.gmail_address or not secrets.gmail_app_password:
            raise RuntimeError(
                "Gmail credentials missing. Set GMAIL_ADDRESS and "
                "GMAIL_APP_PASSWORD in your .env file."
            )
        logger.info("Connecting to %s:%s", cfg.imap_host, cfg.imap_port)
        self._conn = imaplib.IMAP4_SSL(cfg.imap_host, cfg.imap_port)
        self._conn.login(secrets.gmail_address, secrets.gmail_app_password)
        self._conn.select("INBOX")

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn.logout()
            self._conn = None

    def __enter__(self) -> "GmailIMAPClient":
        self.connect()
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ------------------------------------------------------------------ #
    # Fetching
    # ------------------------------------------------------------------ #
    def fetch(
        self,
        limit: Optional[int] = None,
        unread_only: Optional[bool] = None,
    ) -> list[EmailMessage]:
        """Fetch up to ``limit`` messages, newest first."""
        if self._conn is None:
            self.connect()
        assert self._conn is not None

        cfg = self.settings.config.email
        limit = limit or cfg.default_limit
        unread_only = cfg.unread_only if unread_only is None else unread_only

        criterion = "UNSEEN" if unread_only else "ALL"
        status, data = self._conn.search(None, criterion)
        if status != "OK":
            logger.warning("IMAP search failed: %s", status)
            return []

        uids = data[0].split()
        uids = uids[::-1][:limit]  # newest first, capped
        logger.info("Found %d message(s) for criterion %s", len(uids), criterion)

        messages: list[EmailMessage] = []
        # Peek by default so we don't flip the \Seen flag unless configured.
        fetch_cmd = "(RFC822)" if cfg.mark_seen else "(BODY.PEEK[])"
        for uid in uids:
            status, payload = self._conn.fetch(uid, fetch_cmd)
            if status != "OK" or not payload or payload[0] is None:
                continue
            raw_bytes = payload[0][1]
            msg = std_email.message_from_bytes(raw_bytes)
            messages.append(self._to_model(uid.decode(), msg))
        return messages

    # ------------------------------------------------------------------ #
    # Parsing helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _decode(value: Optional[str]) -> str:
        if not value:
            return ""
        try:
            return str(make_header(decode_header(value)))
        except Exception:  # noqa: BLE001
            return value

    def _to_model(self, uid: str, msg: Message) -> EmailMessage:
        return EmailMessage(
            uid=uid,
            sender=self._decode(msg.get("From")),
            subject=self._decode(msg.get("Subject")) or "(no subject)",
            date=msg.get("Date"),
            body=self._extract_body(msg),
        )

    @staticmethod
    def _extract_body(msg: Message) -> str:
        """Return the best-effort plain-text body."""
        if msg.is_multipart():
            for part in msg.walk():
                ctype = part.get_content_type()
                disp = str(part.get("Content-Disposition") or "")
                if ctype == "text/plain" and "attachment" not in disp:
                    return GmailIMAPClient._decode_payload(part)
            # Fall back to the first text/* part.
            for part in msg.walk():
                if part.get_content_type().startswith("text/"):
                    return GmailIMAPClient._decode_payload(part)
            return ""
        return GmailIMAPClient._decode_payload(msg)

    @staticmethod
    def _decode_payload(part: Message) -> str:
        payload = part.get_payload(decode=True)
        if payload is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        try:
            return payload.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            return payload.decode("utf-8", errors="replace")
