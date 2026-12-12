"""Logging configuration."""

import logging
import json
import sys

from app.core.config import settings


class StagingFormatter(logging.Formatter):
    def format(self, record):
        # Arbitrary library messages/exception strings can contain credentials.
        # S1 only serializes explicitly curated metadata; never bodies or headers.
        event = getattr(record, "s1_event", None)
        safe = {k: event[k] for k in ("request_id", "endpoint", "status", "duration_ms", "version") if k in event} if isinstance(event, dict) else {"event": "service_log", "logger": record.name, "level": record.levelname}
        return json.dumps({'process_id': record.process, **safe}, ensure_ascii=False)


def setup_logging() -> logging.Logger:
    """Configure and return the root logger."""
    level = logging.DEBUG if settings.app_debug else logging.INFO

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.addHandler(handler)
    if settings.app_env == "staging":
        for output in root_logger.handlers:
            output.setFormatter(StagingFormatter())
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine", "httpx", "httpcore"):
            for output in logging.getLogger(name).handlers:
                output.setFormatter(StagingFormatter())

    return logging.getLogger(settings.app_name)


logger = setup_logging()
