"""Scheduler (D-016 / O-18).

APScheduler 3.11.x AsyncIOScheduler using an in-memory job store and the
FastAPI lifespan. Scheduling is disabled in automated tests and requires a
single backend process. Scheduled and manual syncs share ``IngestionService``
so single-flight and idempotency guarantees are identical.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.models.identity import User
from app.providers.fixture import FIXTURE_PROVIDER
from app.services.ingestion import IngestionService
from app.services.observability import safe_error_summary

logger = logging.getLogger("dworth.scheduler")

SCHEDULED_SYNC_JOB_ID = "scheduled_fixture_sync_all_users"


def scheduled_fixture_sync(settings: Settings, session_factory: sessionmaker[Session]) -> None:
    """Run the fixture sync for every active user using the shared service."""
    if not settings.fixture_mode or settings.app_env == "production":
        logger.info("Scheduled sync skipped: no enabled providers")
        return
    db = session_factory()
    try:
        user_ids = list(
            db.scalars(select(User.id).where(User.is_active.is_(True))).all()
        )
        for user_id in user_ids:
            try:
                IngestionService(db, settings).run_sync(
                    provider_code=FIXTURE_PROVIDER,
                    scope="all",
                    trigger="scheduled",
                    user_id=user_id,
                )
            except AppError as exc:
                if exc.code == "sync_in_flight":
                    logger.info("Scheduled sync skipped for user %s: sync already running", user_id)
                else:
                    logger.warning(
                        "Scheduled sync failed for user %s: %s", user_id, safe_error_summary(exc)
                    )
            except Exception as exc:  # noqa: BLE001 - never let a job crash the scheduler
                db.rollback()
                logger.error(
                    "Scheduled sync error for user %s: %s", user_id, safe_error_summary(exc)
                )
    finally:
        db.close()


def create_scheduler(
    settings: Settings, session_factory: sessionmaker[Session]
) -> AsyncIOScheduler:
    if settings.app_env == "test":
        raise RuntimeError("Scheduler must be disabled in automated tests")
    if settings.worker_count != 1:
        raise RuntimeError("Scheduler requires exactly one backend process (worker_count=1)")
    if settings.scheduler_fixture_interval_minutes < 1:
        raise RuntimeError("Scheduler interval must be at least 1 minute")

    scheduler = AsyncIOScheduler(
        timezone=settings.scheduler_timezone,
        job_defaults={
            "coalesce": True,
            "max_instances": 1,
            "misfire_grace_time": 60,
        },
    )
    scheduler.add_job(
        scheduled_fixture_sync,
        trigger="interval",
        minutes=settings.scheduler_fixture_interval_minutes,
        id=SCHEDULED_SYNC_JOB_ID,
        replace_existing=True,
        kwargs={"settings": settings, "session_factory": session_factory},
    )
    return scheduler
