"""Daily advisor at 06:00 Asia/Tokyo inside the API process.

Every API worker starts a scheduler, so every worker fires at 06:00. A lock lets
only one of them run, and the jobs table row "advisor:<date>" stops a second
run on the same day.
"""

import logging
import os
import threading
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from . import jobs, store as s, weather

TOKYO = ZoneInfo("Asia/Tokyo")
LOCK_KEY = 41_906_001  # any fixed number shared by all workers
_process_lock = threading.Lock()  # SQLite fallback for tests: one process only


@contextmanager
def single_runner(path=None):
    """Yield True for the one caller that holds the lock, False for everyone else."""
    db = s.engine(s.location(path))
    if db.dialect.name != "postgresql":
        acquired = _process_lock.acquire(blocking=False)
        try:
            yield acquired
        finally:
            if acquired:
                _process_lock.release()
        return
    # Session-level advisory lock on its own autocommit connection: no transaction stays open.
    with db.connect() as conn:
        conn = conn.execution_options(isolation_level="AUTOCOMMIT")
        acquired = conn.scalar(sa.text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY})
        try:
            yield acquired
        finally:
            if acquired:
                conn.execute(sa.text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})


def run_advisor(today=None, path=None):
    """Run the advisor once per Japan date. Returns "ran", "skipped" or "failed"; never raises."""
    today = today or datetime.now(TOKYO).date()
    try:
        with single_runner(path) as mine:
            ident = f"advisor:{today}"
            if not mine or jobs.get(ident, path):
                return "skipped"
            weather.run_daily(today, path, job=ident)
            return "ran"
    except Exception:
        logging.exception("Daily advisor failed")
        return "failed"


def start():
    """Start the 06:00 schedule unless ADVISOR_SCHEDULE=0. Returns the scheduler or None."""
    if os.getenv("ADVISOR_SCHEDULE", "1") == "0":
        return None
    scheduler = BackgroundScheduler(timezone=TOKYO)
    scheduler.add_job(
        run_advisor,
        CronTrigger(hour=6, minute=0, timezone=TOKYO),
        id="daily-advisor",
        coalesce=True,
        misfire_grace_time=3600,
    )
    scheduler.start()
    return scheduler
