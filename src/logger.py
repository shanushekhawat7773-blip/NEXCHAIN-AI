"""Structured logging setup for NEXCHAIN AI."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from src.config import BASE_DIR, settings


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger writing to console and rotating-safe file."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(fmt)
    logger.addHandler(console)

    try:
        log_dir: Path = BASE_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / "nexchain.log", encoding="utf-8")
        fh.setLevel(level)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        # Read-only filesystem fallback — console logging still works
        pass

    logger.propagate = False
    return logger
