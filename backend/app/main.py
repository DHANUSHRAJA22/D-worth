from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    accounts,
    analytics,
    alerts,
    audit,
    auth,
    calendar,
    cards,
    decisions,
    esop,
    goals,
    health,
    imports,
    instruments,
    liabilities,
    manual_valuations,
    market,
    money_manager,
    net_worth,
    portfolios,
    providers,
    recurring,
    reports,
    sync,
    tax,
    transactions,
    valuation,
)
from app.core.config import Settings, get_settings
from app.core.db import build_session_factory
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.security import LoginThrottle
from app.services.scheduler import create_scheduler

logger = logging.getLogger('dworth')


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    scheduler = None
    if settings.scheduler_enabled:
        if settings.app_env == 'test':
            raise RuntimeError('Scheduler must be disabled in automated tests')
        web_concurrency = os.environ.get('WEB_CONCURRENCY', '1').strip() or '1'
        if web_concurrency != '1':
            raise RuntimeError(
                'Scheduler requires a single backend process; WEB_CONCURRENCY must be 1'
            )
        scheduler = create_scheduler(settings, app.state.session_factory)
        scheduler.start()
        app.state.scheduler = scheduler
        logger.info('Scheduler started with in-memory job store')
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
            app.state.scheduler = None
            logger.info('Scheduler stopped')


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    app = FastAPI(
        title='D-worth API',
        description='Personal wealth and portfolio tracking and analytics API.',
        version='0.1.0',
        docs_url='/api/docs',
        redoc_url=None,
        openapi_url='/api/openapi.json',
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = build_session_factory(settings)
    app.state.login_throttle = LoginThrottle()
    app.state.scheduler = None

    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=['GET', 'POST', 'PATCH', 'PUT', 'DELETE', 'OPTIONS'],
        allow_headers=['Content-Type', settings.csrf_header_name, 'X-Request-ID'],
        expose_headers=['X-Request-ID'],
    )

    @app.middleware('http')
    async def request_context_and_security_headers(request: Request, call_next):
        supplied = request.headers.get('X-Request-ID')
        request_id = (
            supplied
            if supplied
            and 1 <= len(supplied) <= 64
            and supplied.replace('-', '').isalnum()
            else uuid.uuid4().hex
        )
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Permissions-Policy'] = (
            'camera=(), microphone=(), geolocation=()'
        )
        if request.url.path.startswith(settings.api_prefix):
            response.headers['Cache-Control'] = 'no-store'
            response.headers['Content-Security-Policy'] = (
                'default-src \'none\'; frame-ancestors \'none\'; base-uri \'none\''
            )
        return response

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(portfolios.router, prefix=prefix)
    app.include_router(accounts.router, prefix=prefix)
    app.include_router(instruments.router, prefix=prefix)
    app.include_router(providers.router, prefix=prefix)
    app.include_router(manual_valuations.router, prefix=prefix)
    app.include_router(sync.router, prefix=prefix)
    app.include_router(imports.router, prefix=prefix)
    app.include_router(transactions.router, prefix=prefix)
    app.include_router(market.router, prefix=prefix)
    app.include_router(valuation.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(alerts.router, prefix=prefix)
    app.include_router(tax.router, prefix=prefix)
    app.include_router(goals.router, prefix=prefix)
    app.include_router(reports.router, prefix=prefix)
    app.include_router(recurring.router, prefix=prefix)
    app.include_router(esop.router, prefix=prefix)
    app.include_router(cards.router, prefix=prefix)
    app.include_router(cards.offers_router, prefix=prefix)
    app.include_router(calendar.router, prefix=prefix)
    app.include_router(money_manager.router, prefix=prefix)
    app.include_router(decisions.router, prefix=prefix)
    app.include_router(liabilities.router, prefix=prefix)
    app.include_router(net_worth.router, prefix=prefix)
    return app


app = create_app()
