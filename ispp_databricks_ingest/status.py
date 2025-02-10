"Write status updates to SI ETL status database"

from typing import Optional
import datetime
import hashlib
import logging
import json
import pyodbc


logger = logging.getLogger("status")


class Status:
    """
    Time process and write status updates to SI ETL status database
    Usage:
        1. Call Status.connect() to open database connection
        2. Create Status objects when subprocesses are
           starting and call status_obj.write() when they finish.
        3. Call Status.write_process_status() at the end of the process.
    """

    _run_id: Optional[str] = None
    _process_name: Optional[str] = None
    _conn: pyodbc.Connection = None
    _cursor: pyodbc.Cursor = None
    _subprocess_count = 0
    _work_count = 0
    _error_count = 0
    _start_time = datetime.datetime.utcnow()

    def __init__(self, subprocess: str):
        self._start_time = datetime.datetime.utcnow()
        self._subprocess = subprocess
        self._did_work = False
        self._info: dict = {}
        self._error_occurred = False
        self._error_info: Optional[str] = None
        type(self)._subprocess_count += 1

    def __getitem__(self, key):
        return self._info[key]

    def __setitem__(self, key, value):
        self._info[key] = value

    def did_work(self) -> None:
        "Flag the process as having done work"
        if not self._did_work:
            self._did_work = True
            type(self)._work_count += 1

    def error(self, message: Optional[str] = None) -> None:
        """Flag the process as having an error
           Optionally log an error message

        Args:
            message (str): Error message
        """
        if not self._error_occurred:
            self._error_occurred = True
            type(self)._error_count += 1
        if message is not None:
            if self._error_info is None:
                self._error_info = message
            else:
                self._error_info = "; ".join([self._error_info, message])

    @classmethod
    def connect(cls, process_name: str, connection_str: str):
        """Connect to database. Run once at start up as 'Status.connect(str)'.

        Args:
            process_name (str): Name of the process, e.g. "Audit Trail Ingestion"
            connection_str (str): Database connection string.
        """
        cls._run_id = hashlib.md5(
            str(cls._start_time).encode(), usedforsecurity=False
        ).hexdigest()
        cls._process_name = process_name
        cls._conn = pyodbc.connect(connection_str, autocommit=True)
        # Pyodbc postgres configuration
        # https://github.com/mkleehammer/pyodbc/wiki/Connecting-to-PostgreSQL
        cls._conn.setencoding(encoding="utf-8")
        cls._conn.maxwrite = 1024 * 1024 * 1024
        cls._cursor = cls._conn.cursor()
        logger.info("Database connected")

    @classmethod
    def close(cls):
        """Close database connection"""
        cls._conn.close()

    def write(self):
        """Write status to subprocess table in database. Call after subprocess completes."""
        logger.info(f"Writing status to database for subprocess {self._subprocess}")
        type(self)._cursor.execute(
            """
            INSERT INTO etl.subprocess_status
            (run_id, process_name, subprocess_name, start_at, end_at, does_work, info, has_error, 
            error_info, log_file)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            type(self)._run_id,
            type(self)._process_name,
            self._subprocess,
            self._start_time,
            datetime.datetime.utcnow(),
            self._did_work,
            json.dumps(self._info) if len(self._info) > 0 else None,
            self._error_occurred,
            self._error_info,
            type(self)._get_logfile(),
        )

    @classmethod
    def write_process_status(cls, info: Optional[dict] = None):
        """Write the status of the process to process table in database based on subprocess data.
        Call this once at the end of the process.
                Args:
                    info (dict): Additional info to write to database.
        """
        logger.info("Writing process status to database")
        cls._cursor.execute(
            """
            INSERT INTO etl.process_status
            (run_id, process_name, start_at, end_at, n_subprocesses, n_worked, n_errored, info, 
            log_file)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            cls._run_id,
            cls._process_name,
            cls._start_time,
            datetime.datetime.utcnow(),
            cls._subprocess_count,
            cls._work_count,
            cls._error_count,
            json.dumps(info) if info is not None else None,
            cls._get_logfile(),
        )

    @staticmethod
    def _get_logfile():
        for handler in logging.root.__dict__["handlers"]:
            if isinstance(handler, logging.FileHandler):
                return handler.__dict__["baseFilename"]
        return None
