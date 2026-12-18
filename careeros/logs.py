"""Logging for the radar, worker and API: plain text or JSON lines, and secrets never reach a log file.

COS_LOG_FORMAT=json writes one JSON object per line (ts, level, logger, msg, exc) for grep, jq or a log shipper;
anything else keeps the readable text format. Either way API keys and bearer tokens are masked.
"""
from __future__ import annotations

import json
import logging
import os
import re

SECRET = re.compile(r"(sk-or-v1-|sk-ant-|sk-proj-|sk-)[A-Za-z0-9_\-]{12,}|(Bearer\s+)[A-Za-z0-9._\-]{12,}|(\bkey=)[A-Za-z0-9._\-]{12,}")


def redact(text: str) -> str:
    return SECRET.sub(lambda m: (m.group(1) or m.group(2) or m.group(3)) + "***", text)


class RedactSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        clean = redact(message)
        if clean != message:
            record.msg, record.args = clean, None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname,
               "logger": record.name, "msg": record.getMessage()}
        if record.exc_info:
            out["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(out, ensure_ascii=False)


def setup(text_format: str = "%(asctime)s %(levelname)s %(name)s %(message)s", level: int = logging.INFO) -> None:
    """Add one stream handler to the root logger, once; handlers others installed (such as pytest's) stay."""
    root = logging.getLogger()
    if any(getattr(h, "_careeros", False) for h in root.handlers):
        return
    handler = logging.StreamHandler()
    handler._careeros = True  # type: ignore[attr-defined]
    handler.addFilter(RedactSecrets())
    handler.setFormatter(JsonFormatter() if os.getenv("COS_LOG_FORMAT", "").lower() == "json" else logging.Formatter(text_format))
    root.addHandler(handler)
    root.setLevel(level)
