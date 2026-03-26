import json
import os
import time
import uuid
from multiprocessing import Pool
from pathlib import Path
import logging

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool

load_dotenv()

SECRET = os.environ.get("PROD_SECRET", "default_secret")
MAX_EXPERIMENTS_PER_USER = 3
engine = create_engine("sqlite:///app.db", poolclass=QueuePool)

SYSTEM_METRICS = {"total_requests": 0, "total_5xx_errors": 0}

logger = logging.getLogger("ab_platform")
logger.setLevel(logging.INFO)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "level": record.levelname,
            "message": record.getMessage(),
            "time": self.formatTime(record, self.datefmt),
            "name": record.name,
        }
        if hasattr(record, "request_path"):
            log_record["request_path"] = record.request_path
        if hasattr(record, "status_code"):
            log_record["status_code"] = record.status_code
        if hasattr(record, "latency"):
            log_record["latency"] = record.latency
        return json.dumps(log_record)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger.handlers = [handler]
logger.propagate = False


def query(q: str, *other: str, read_only=False, **params):
    with engine.connect() as conn:
        conn.execution_options(read_only=read_only)
        result = conn.execute(text(q), params)
        for sql in other:
            result = conn.execute(text(sql), params)

        rows = result.mappings().all() if result and result.returns_rows else []

        conn.commit()
        return rows


def timeout_query(q: str, *args, **kwargs):
    try:
        with Pool(1) as pool:
            return pool.apply_async(lambda: query(q, *args, **kwargs)).get(2)
    except Exception:
        raise HTTPException(400, "Query timed out or failed")


def log_history(type: str, details: dict):
    # Ensure details is a dict and add metadata
    if not isinstance(details, dict):
        details = {"value": details}

    details["_timestamp"] = time.time()
    details["_type"] = type

    query(
        "INSERT INTO history (id, type, details) VALUES (:id, :type, :details)",
        id=str(uuid.uuid4()),
        type=type,
        details=json.dumps(details),
    )
    # Also print to stdout for container logging
    print(json.dumps({"level": "INFO", "type": type, "details": details}))


def notify(what: str, whom: str):
    """Send notification to all verified channels for `whom` (user email)."""
    subs = query(
        "SELECT channel, target FROM notification_subscriptions WHERE user_email=:email AND verified=1",
        email=whom,
    )
    for sub in subs:
        try:
            if sub["channel"] == "email":
                from src.notify import send_email

                send_email(sub["target"], "LOTTY Notification", what)
            elif sub["channel"] == "telegram":
                from src.notify import send_telegram

                send_telegram(sub["target"], what)
        except Exception:
            logger.warning(f"Failed to notify {sub['channel']}:{sub['target']}")


def init_db():
    query(*Path("src/scheme.sql").read_text().split(";"))


def load_mock():
    """Load mock/demo data if mock.sql exists. Uses raw sqlite3 to avoid SQLAlchemy :param parsing."""
    mock_path = Path("mock.sql")
    if mock_path.exists():
        import sqlite3

        db_url = str(engine.url).replace("sqlite:///", "")
        conn = sqlite3.connect(db_url)
        conn.executescript(mock_path.read_text())
        conn.close()
