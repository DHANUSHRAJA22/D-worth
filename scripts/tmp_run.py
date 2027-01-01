import os
import subprocess
import time
import urllib.request

base = os.path.join(os.getcwd(), "backend")
env = os.environ.copy()
env["DWORTH_OWNER_DATABASE_URL"] = os.environ.get(
    "DWORTH_OWNER_DATABASE_URL",
    "postgresql+psycopg://dworth_owner@localhost:5433/dworth",
)
env["DWORTH_DATABASE_URL"] = os.environ.get(
    "DWORTH_DATABASE_URL",
    "postgresql+psycopg://dworth_app@localhost:5433/dworth",
)
env["DWORTH_FIXTURE_MODE"] = "true"
env["DWORTH_COOKIE_SECURE"] = "false"
env["DWORTH_SCHEDULER_ENABLED"] = "false"
proc = subprocess.Popen(
    [os.path.join(base, ".venv/Scripts/python.exe"), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
    cwd=base,
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
try:
    url = "http://127.0.0.1:8000/api/v1/health"
    for _ in range(60):
        if proc.poll() is not None:
            print("process exited", proc.returncode)
            break
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                print("STATUS", resp.status, resp.read().decode())
                break
        except Exception:
            time.sleep(1)
    else:
        print("no response in 60s")
finally:
    proc.terminate()
    try:
        out, _ = proc.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
    print("--- server output ---")
    print(out[-4000:])
