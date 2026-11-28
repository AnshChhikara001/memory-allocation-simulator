"""Activity logging. Every allocation, free, compaction and error is written
to logs/memsim.log so a run can be audited after it finishes."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR = os.environ.get(
    "MEMSIM_LOG_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs"),
)
LOG_FILE = os.path.join(LOG_DIR, "memsim.log")

_configured = False


def get_logger(name: str = "memsim") -> logging.Logger:
    global _configured
    logger = logging.getLogger("memsim")
    if not _configured:
        logger.setLevel(logging.DEBUG)
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3,
                                          encoding="utf-8")
            handler.setFormatter(logging.Formatter(
                "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                "%Y-%m-%d %H:%M:%S"))
            logger.addHandler(handler)
        except OSError:
            # Read-only folder: keep running, just without a log file.
            logger.addHandler(logging.NullHandler())
        logger.propagate = False
        _configured = True
    return logger if name == "memsim" else logger.getChild(name.split(".")[-1])
