"""Configure python logging module for the application."""

import os
import datetime as dt
import json
from typing import Literal
from typing import Optional
import logging.handlers
import logging.config

config: dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {
            "format": "[%(levelname)s|%(name)s] %(asctime)s: %(message)s",
            "datefmt": "%Y-%m-%dT%H:%M:%S%z",
        },
        "json": {
            "()": f"{__name__}.MyJSONFormatter",
            "fmt_keys": {
                "level": "levelname",
                "message": "message",
                "timestamp": "timestamp",
                "logger": "name",
                "module": "module",
                "function": "funcName",
                "line": "lineno",
                "thread_name": "threadName",
            },
        },
        "email": {
            "()": f"{__name__}.MyEmailFormatter",
            "fmt_keys": {
                "level": "levelname",
                "message": "message",
                "timestamp": "timestamp",
                "logger": "name",
                "module": "module",
                "function": "funcName",
                "line": "lineno",
                "thread_name": "threadName",
            },
        },
    },
    "filters": {"no_errors": {"()": f"{__name__}.NonErrorFilter"}},
    "handlers": {
        "stderr": {
            "class": "logging.StreamHandler",
            "level": "WARNING",
            "formatter": "simple",
            "stream": "ext://sys.stderr",
        },
        "stdout": {
            "class": "logging.StreamHandler",
            "formatter": "simple",
            "stream": "ext://sys.stdout",
            "filters": ["no_errors"],
        },
        "file_json": {
            "class": "logging.FileHandler",
            "level": "DEBUG",
            "formatter": "json",
            "filename": "dev.log.jsonl",
        },
        "smtp": {
            "level": "ERROR",
            "formatter": "email",
            "class": "logging.handlers.SMTPHandler",
            "mailhost": ("smtp.office365.com", 587),
            "credentials": [],
            "secure": (),
            "fromaddr": "ITapplications@beigene.com",
            "toaddrs": [],
            "subject": "ERROR in Process",
        },
    },
    "loggers": {
        "root": {
            "level": "DEBUG",
            "handlers": ["stdout", "stderr", "file_json", "smtp"],
        }
    },
}


def setup(
    process_name: str,
    dirpath: Optional[str] = None,
    stdout: bool = True,
    stderr: bool = True,
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "DEBUG",
    email_credentials: Optional[list[str]] = None,
    email_recipients: Optional[list[str]] = None,
) -> None:
    """Setup logging for the process.

    Args:
        process_name (str): Name of process (goes in email subject)
        dirpath (str, optional): Full directory path for log output.
            A new log file will be created here each run.
            If None, logging is not output to a file. Defaults to None.
        stdout (bool, optional): Output debug and info logs to stdout. Defaults to True.
        stderr (bool, optional): Output warning, error, critical logs to stderr. Defaults to True.
        level (Literal[DEBUG, INFO, WARNING, ERROR, CRITICAL], optional): Omit logs below this
            level for all outputs. Defaults to "DEBUG" (no logs omitted).
        email_credentrials (list[str], optional): list with email credentials (length=2).
            E.g., ['ITapplications@beigene.com', 'password']
        email_recipients (list[str], optional): list of email recipients. E.g.,
            ['firstname.lastname@beigene.com']

    """
    handlers = []
    if dirpath is not None:
        current_time = dt.datetime.utcnow().strftime("%Y-%m-%dT%H-%M-%SUTC")
        file = os.path.join(os.path.expanduser(dirpath), f"{current_time}.log.jsonl")
        handlers.append("file_json")
        config["handlers"]["file_json"]["filename"] = file
    if stdout:
        handlers.append("stdout")
    if stderr:
        handlers.append("stderr")
    if (email_credentials is not None) and (email_recipients is not None):
        handlers.append("smtp")
        config["handlers"]["smtp"]["subject"] = f"Error in {process_name}"
        config["handlers"]["smtp"]["credentials"] = email_credentials
        config["handlers"]["smtp"]["toaddrs"] = email_recipients
    else:
        config["handlers"].pop("smtp")

    config["loggers"]["root"]["handlers"] = handlers
    config["loggers"]["root"]["level"] = level

    logging.config.dictConfig(config)


LOG_RECORD_BUILTIN_ATTRS = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
    "taskName",
}


class MyJSONFormatter(logging.Formatter):
    """Formatter for the python logging module that outputs jsonl (JSON Lines) logs"""

    def __init__(
        self,
        *,
        fmt_keys: Optional[dict[str, str]] = None,
    ):
        super().__init__()
        self.fmt_keys = fmt_keys if fmt_keys is not None else {}

    def format(self, record: logging.LogRecord) -> str:
        message = self._prepare_log_dict(record)
        return json.dumps(message, default=str)

    def _prepare_log_dict(self, record: logging.LogRecord):
        always_fields = {
            "message": record.getMessage(),
            "timestamp": dt.datetime.fromtimestamp(
                record.created, tz=dt.timezone.utc
            ).isoformat(),
        }
        if record.exc_info is not None:
            always_fields["exc_info"] = self.formatException(record.exc_info)

        if record.stack_info is not None:
            always_fields["stack_info"] = self.formatStack(record.stack_info)

        message = {
            key: (
                msg_val
                if (msg_val := always_fields.pop(val, None)) is not None
                else getattr(record, val)
            )
            for key, val in self.fmt_keys.items()
        }
        message.update(always_fields)

        for key, val in record.__dict__.items():
            if key not in LOG_RECORD_BUILTIN_ATTRS:
                message[key] = val

        return message


class MyEmailFormatter(MyJSONFormatter):
    """Formatter for the python logging module that outputs text in format for Emails"""

    def format(self, record: logging.LogRecord) -> str:
        message = self._prepare_log_dict(record)
        logfile = get_logfile() or "Not written to a FileHandler"
        if "exc_info" in message:
            traceback = f"\n\n{message.pop('exc_info')}"
        else:
            traceback = ""
        return (
            "An error occurred in a python process. Here's the log line:\n\n"
            + json.dumps(message, default=str, indent=4)
            + traceback
            + f"\n\n\nFull log file: {logfile}"
        )


class NonErrorFilter(logging.Filter):
    """Filter for the python logging module that removes warnings and errors.
    Apply to stdout when warnings and errors are going to stderr to prevent double output.
    """

    def filter(self, record: logging.LogRecord):
        return record.levelno <= logging.INFO


def get_logfile():
    """If a Filehandler is configured, return path to file it's writing to"""
    for handler in logging.root.__dict__["handlers"]:
        if isinstance(handler, logging.FileHandler):
            return handler.__dict__["baseFilename"]
    return None
