from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.models.ingestion import SyncRun
from app.services.ingestion import IngestionService
from app.services.scheduler import (
    SCHEDULED_SYNC_JOB_ID,
    create_scheduler,
    scheduled_fixture_sync,
)
from tests.test_ingestion import setup_fixture_accounts


def test_scheduler_is_refused_in_tests_and_requires_single_process(settings):
    with pytest.raises(RuntimeError):
        create_scheduler(settings, None)  # type: ignore[arg-type]

    dev = settings.model_copy(update={"app_env": "development", "scheduler_enabled": True})
    scheduler = create_scheduler(dev, None)  # type: ignore[arg-type]
    job = scheduler.get_job(SCHEDULED_SYNC_JOB_ID)
    assert job is not None
    assert scheduler._job_defaults["max_instances"] == 1
    assert scheduler._job_defaults["coalesce"] is True
    assert scheduler._job_defaults["misfire_grace_time"] == 60
    scheduler.shutdown(wait=False) if scheduler.running else None

    # Direct construction with worker_count != 1 is rejected.
    settings_with_two_workers = type(dev).model_construct(
        **{**dev.model_dump(), "worker_count": 2, "scheduler_enabled": True}
    )
    with pytest.raises(RuntimeError):
        create_scheduler(settings_with_two_workers, None)  # type: ignore[arg-type]


def test_scheduled_job_uses_shared_ingestion_service_and_is_idempotent(
    settings, session_factory, user_factory
):
    user = user_factory("scheduled@example.com")
    # Create a linked automatic account directly for the user.
    from app.models.portfolio import Account, Portfolio, ProviderAccountLink

    db = session_factory()
    try:
        portfolio = Portfolio(user_id=user.id, name="Main", base_currency="INR")
        db.add(portfolio)
        db.flush()
        account = Account(
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_type="indian_broker",
            label="Broker",
            currency="INR",
            entry_mode="automatic",
        )
        db.add(account)
        db.flush()
        db.add(
            ProviderAccountLink(
                user_id=user.id,
                provider_code="fixture",
                account_id=account.id,
                external_account_ref="demo-in-1",
                status="active",
            )
        )
        db.commit()
    finally:
        db.close()

    scheduled_fixture_sync(settings, session_factory)
    db = session_factory()
    try:
        runs = list(db.scalars(select(SyncRun)).all())
        assert len(runs) == 1
        assert runs[0].trigger == "scheduled"
        assert runs[0].scope == "all"
        assert runs[0].status == "succeeded"
        assert runs[0].user_id == user.id
        assert runs[0].stats["created"] > 0
        first_id = runs[0].id
    finally:
        db.close()

    scheduled_fixture_sync(settings, session_factory)
    db = session_factory()
    try:
        runs = list(db.scalars(select(SyncRun).order_by(SyncRun.started_at)).all())
        assert len(runs) == 2
        second = [r for r in runs if r.id != first_id][0]
        assert second.status == "succeeded"
        assert second.stats["created"] == 0
        assert second.stats["skipped"] > 0
    finally:
        db.close()


def test_scheduled_job_skips_without_fixture_mode(settings, session_factory, user_factory):
    user_factory("scheduled-off@example.com")
    disabled = settings.model_copy(update={"fixture_mode": False})
    scheduled_fixture_sync(disabled, session_factory)
    db = session_factory()
    try:
        assert list(db.scalars(select(SyncRun)).all()) == []
    finally:
        db.close()


def test_scheduled_job_skips_when_single_flight_is_active(settings, session_factory, user_factory):
    user = user_factory("scheduled-flight@example.com")
    db = session_factory()
    try:
        db.add(
            SyncRun(
                user_id=user.id,
                provider_code="fixture",
                scope="all",
                trigger="manual",
                status="running",
                stats={},
            )
        )
        db.commit()
    finally:
        db.close()
    # Must not raise even though the single-flight guard rejects the run.
    scheduled_fixture_sync(settings, session_factory)
    db = session_factory()
    try:
        runs = list(db.scalars(select(SyncRun)).all())
        assert len(runs) == 1
        assert runs[0].trigger == "manual"
    finally:
        db.close()


def test_lifespan_starts_and_gracefully_stops_scheduler(settings, session_factory, user_factory):
    user_factory("lifespan@example.com")
    dev = settings.model_copy(
        update={
            "app_env": "development",
            "scheduler_enabled": True,
            "scheduler_fixture_interval_minutes": 60,
        }
    )
    application = create_app(dev)
    application.state.session_factory = session_factory
    assert application.state.scheduler is None
    with TestClient(application) as client:
        assert application.state.scheduler is not None
        assert application.state.scheduler.running is True
        health = client.get("/api/v1/health").json()
        assert health["scheduler"] == "enabled"
    # Shut down cleanly with the FastAPI lifespan.
    assert application.state.scheduler is None


def test_scheduler_disabled_in_test_environment(settings, session_factory):
    application = create_app(settings)
    application.state.session_factory = session_factory
    with TestClient(application) as client:
        assert application.state.scheduler is None
        assert client.get("/api/v1/health").json()["scheduler"] == "disabled"


def test_lifespan_rejects_multiple_workers(settings, session_factory, monkeypatch):
    dev = settings.model_copy(update={"app_env": "development", "scheduler_enabled": True})
    application = create_app(dev)
    application.state.session_factory = session_factory
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    with pytest.raises(RuntimeError):
        with TestClient(application):
            pass
