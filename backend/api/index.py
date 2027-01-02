"""Vercel / serverless ASGI entrypoint for the D-worth FastAPI backend.

NOTE: Scheduled background jobs (APScheduler) must stay disabled
(``DWORTH_SCHEDULER_ENABLED=false``) in serverless runtimes. Market prices
refresh strictly on manual user request via ``POST /api/v1/market/refresh``.
"""

from app.main import app  # noqa: F401
