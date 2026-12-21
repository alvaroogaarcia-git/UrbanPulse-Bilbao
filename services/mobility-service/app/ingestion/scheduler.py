"""In-process scheduled jobs (APScheduler 3.x)."""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import text

from ..config import get_settings
from ..db import transaction
from . import euskadi_aq, gbfs, wikidata
from .parsers import LOCAL_TZ

log = logging.getLogger("ingestion.scheduler")


def cleanup() -> None:
    """Retention: bike status 7 days, AQ 30 days, expired plans, run log 30 days."""
    with transaction() as conn:
        conn.execute(text("DELETE FROM bike_station_status WHERE reported_at < now() - interval '7 days'"))
        conn.execute(text("DELETE FROM aq_measurement WHERE measured_at < now() - interval '30 days'"))
        conn.execute(text("DELETE FROM route_plan WHERE expires_at < now()"))
        conn.execute(text("DELETE FROM ingestion_run WHERE started_at < now() - interval '30 days'"))


def build_scheduler() -> BackgroundScheduler:
    s = get_settings()
    now = datetime.now(LOCAL_TZ)
    sched = BackgroundScheduler(timezone="Europe/Madrid", job_defaults={"coalesce": True, "max_instances": 1})
    sched.add_job(gbfs.run, "interval", seconds=s.gbfs_interval_s, id="gbfs", next_run_time=now)
    # Hourly data: run at start-up and every hour at HH:15 (publication delay)
    sched.add_job(euskadi_aq.run, "date", run_date=now + timedelta(seconds=3), id="aq-initial")
    sched.add_job(euskadi_aq.run, "cron", minute=15, id="aq-hourly")
    sched.add_job(wikidata.run, "interval", hours=s.poi_refresh_hours, id="wikidata",
                  next_run_time=now + timedelta(seconds=10))
    sched.add_job(cleanup, "interval", hours=1, id="cleanup", next_run_time=now + timedelta(minutes=5))
    return sched
