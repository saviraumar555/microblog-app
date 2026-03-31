import json
import logging
from datetime import datetime
from logging import Logger
from pathlib import Path
from typing import Any, Optional


LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

JSON_LOG_PATH = LOG_DIR / "app.json"
MARKDOWN_LOG_PATH = LOG_DIR / "app.md"


class JsonFormatter(logging.Formatter):
	"""Format log records as one JSON object per line."""

	def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
		log_record: dict[str, Any] = {
			"timestamp": datetime.utcnow().isoformat() + "Z",
			"level": record.levelname,
			"logger": record.name,
			"message": record.getMessage(),
		}

		for attr in ("user_id", "username", "action", "endpoint", "method", "status_code"):
			if hasattr(record, attr):
				log_record[attr] = getattr(record, attr)

		return json.dumps(log_record, ensure_ascii=False)


class MarkdownFormatter(logging.Formatter):
	"""Format log records as Markdown bullet points for a human summary file."""

	def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
		ts = datetime.utcnow().isoformat() + "Z"
		message = record.getMessage()

		extra_parts: list[str] = []
		for attr in ("user_id", "username", "action", "endpoint", "method", "status_code"):
			if hasattr(record, attr):
				value = getattr(record, attr)
				if value is not None:
					extra_parts.append(f"{attr}={value}")

		if extra_parts:
			return f"- [{ts}] {record.levelname}: {message} (" + ", ".join(extra_parts) + ")"
		return f"- [{ts}] {record.levelname}: {message}"


_def_marker_attr = "_microblog_logging_configured"


def get_logger(name: str = "microblog") -> Logger:
	"""Return a logger configured for structured JSON and Markdown logging.

	The logger writes:
	- JSON lines to logs/app.json
	- Markdown summary bullets to logs/app.md
	- Human-readable messages to stdout
	"""

	logger = logging.getLogger(name)

	if getattr(logger, _def_marker_attr, False):
		return logger

	logger.setLevel(logging.INFO)
	logger.propagate = False

	json_handler = logging.FileHandler(JSON_LOG_PATH, encoding="utf-8")
	json_handler.setLevel(logging.INFO)
	json_handler.setFormatter(JsonFormatter())

	md_handler = logging.FileHandler(MARKDOWN_LOG_PATH, encoding="utf-8")
	md_handler.setLevel(logging.INFO)
	md_handler.setFormatter(MarkdownFormatter())

	console_handler = logging.StreamHandler()
	console_handler.setLevel(logging.INFO)
	console_handler.setFormatter(
		logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")
	)

	logger.addHandler(json_handler)
	logger.addHandler(md_handler)
	logger.addHandler(console_handler)

	setattr(logger, _def_marker_attr, True)
	return logger


def log_event(
	action: str,
	*,
	logger: Optional[Logger] = None,
	level: int = logging.INFO,
	**extra: Any,
) -> None:
	"""Convenience helper to log a structured event.

	Example:
	    log_event("user_signup", user_id=1, username="alice")
	"""

	if logger is None:
		logger = get_logger()

	logger.log(level, action, extra={"action": action, **extra})
