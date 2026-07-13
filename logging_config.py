"""Central logging configuration.

Logs go to both the console (via Rich) and a rotating file. Call
:func:`setup_logging` once at startup (the CLI does this for you).
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from rich.logging import RichHandler

from auto.config import get_settings

_CONFIGURED = False


def setup_logging(level: str | None = None) -> None:
    """Configure root logging handlers (idempotent)."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    settings = get_settings()
    log_level = (level or settings.config.logging.level).upper()

    root = logging.getLogger()
    root.setLevel(log_level)

    # Console handler — pretty, human-friendly.
    console = RichHandler(rich_tracebacks=True, show_path=False, markup=False)
    console.setLevel(log_level)
    console.setFormatter(logging.Formatter("%(message)s", datefmt="[%X]"))
    root.addHandler(console)

    # File handler — full detail, rotated at ~1 MB.
    file_handler = RotatingFileHandler(
        settings.log_file(), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        )
    )
    root.addHandler(file_handler)

    # Quiet down noisy third-party loggers.
    for noisy in ("httpx", "urllib3", "google_genai", "openai", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a module logger, ensuring logging is configured first."""
    setup_logging()
    return logging.getLogger(name)
