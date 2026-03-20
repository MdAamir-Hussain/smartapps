"""
Call configure_logging() once at app startup.
Writes structured logs to both stdout and logs/app.log.
"""
import logging
import logging.handlers
import os
import sys


def configure_logging():
    level = logging.getLevelName(os.getenv("LOG_LEVEL", "INFO").upper())
    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)
    rotating = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "app.log"),
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    handlers.append(rotating)

    logging.basicConfig(level=level, format=fmt, datefmt=datefmt, handlers=handlers)

    # Suppress noisy third-party loggers
    for noisy in ("urllib3", "PIL", "matplotlib", "watchdog"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
