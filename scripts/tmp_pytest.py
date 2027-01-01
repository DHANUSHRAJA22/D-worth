import os
import subprocess
import sys

base = os.path.join(os.getcwd(), "backend")
env = os.environ.copy()
env["DWORTH_OWNER_DATABASE_URL"] = os.environ.get(
    "DWORTH_OWNER_DATABASE_URL",
    "postgresql+psycopg://dworth_owner@localhost:5433/dworth",
)
env["DWORTH_DATABASE_URL"] = os.environ.get(
    "DWORTH_DATABASE_URL",
    "postgresql+psycopg://dworth_app@localhost:5433/dworth_test",
)
r = subprocess.run(
    [os.path.join(base, ".venv/Scripts/python.exe"), "-m", "pytest", "-q", "--maxfail=1"],
    cwd=base,
    env=env,
    capture_output=True,
    text=True,
)
print("rc", r.returncode)
print(r.stdout[-4000:])
print(r.stderr[-2000:])
