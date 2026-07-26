"""
SignalWatch — Centralized logging configuration.

Usage:
    from src.utils.logger import get_logger
    logger = get_logger(__name__)
    logger.info("Pipeline started", extra={...})
"""

import logging
import sys
from typing import Optional

from src.utils.config import load_settings


_CONFIGURED = False


def setup_logging(level: Optional[str] = None, fmt: Optional[str] = None) -> None:
    """Configure the root logger once. Subsequent calls are no-ops."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True

    settings = load_settings()
    log_cfg = settings.get("logging", {})

    level = level or log_cfg.get("level", "INFO")
    fmt = fmt or log_cfg.get(
        "format",
        "%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(fmt))

    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(handler)

    # Silence noisy third-party loggers
    logging.getLogger("py4j").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger, ensuring logging is configured."""
    setup_logging()
    return logging.getLogger(name)
