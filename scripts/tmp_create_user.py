import os
import sys

env = os.environ.copy()
env["DWORTH_DATABASE_URL"] = "postgresql+psycopg://dworth_app@localhost:5433/dworth"
env["DWORTH_OWNER_DATABASE_URL"] = "postgresql+psycopg://dworth_owner@localhost:5433/dworth"
env["DWORTH_APP_ENV"] = "development"
env["DWORTH_COOKIE_SECURE"] = "false"
env["DWORTH_FRONTEND_ORIGIN"] = "http://localhost:3000"
env["DWORTH_FIXTURE_MODE"] = "true"
env["DWORTH_SCHEDULER_ENABLED"] = "false"
os.environ.update(env)

base = os.path.join(os.getcwd(), "backend")
sys.path.insert(0, base)
from app.core.config import Settings  # noqa: E402
from app.core.db import build_session_factory  # noqa: E402
from app.services.auth import create_user_by_operator  # noqa: E402

settings = Settings()
factory = build_session_factory(settings)
db = factory()
try:
    user = create_user_by_operator(
        db,
        settings,
        email="demo@dworth.local",
        username=None,
        password="localdev-password-123",
        base_currency="INR",
        timezone_name="Asia/Kolkata",
    )
    print("created", user.email, user.id)
finally:
    db.close()
