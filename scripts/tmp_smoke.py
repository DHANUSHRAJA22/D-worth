import os
import subprocess
import time
import urllib.request
import urllib.error
import http.cookiejar

base = os.path.join(os.getcwd(), "backend")
frontend = os.path.join(os.getcwd(), "frontend")
be_env = os.environ.copy()
be_env["DWORTH_OWNER_DATABASE_URL"] = "postgresql+psycopg://dworth_owner@localhost:5433/dworth"
be_env["DWORTH_DATABASE_URL"] = "postgresql+psycopg://dworth_app@localhost:5433/dworth"
be_env["DWORTH_FIXTURE_MODE"] = "true"
be_env["DWORTH_COOKIE_SECURE"] = "false"
be_env["DWORTH_SCHEDULER_ENABLED"] = "false"

be = subprocess.Popen(
    [os.path.join(base, ".venv/Scripts/python.exe"), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
    cwd=base, env=be_env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
)
fe_env = os.environ.copy()
fe_env["BACKEND_API_URL"] = "http://127.0.0.1:8000"
fe_env["NEXT_PUBLIC_BACKEND_API_URL"] = "http://127.0.0.1:8000"
fe = subprocess.Popen(
    ["npm.cmd", "run", "dev", "--", "-p", "3000"],
    cwd=frontend, env=fe_env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
)

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def wait(url, proc, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                return True
        except Exception:
            time.sleep(1)
    return False


def req(url, method="GET", headers=None, body=None):
    data = body.encode() if body else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with opener.open(request, timeout=10) as resp:
            return resp.status, resp.read().decode()[:600]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()[:600]
    except Exception as exc:
        return None, str(exc)


try:
    wait("http://127.0.0.1:8000/api/v1/health", be)
    wait("http://127.0.0.1:3000/sign-in", fe)
    time.sleep(3)
    print("GET /dashboard anon:", req("http://127.0.0.1:3000/dashboard"))
    status, body = req(
        "http://127.0.0.1:3000/api/v1/auth/login",
        method="POST",
        headers={"Content-Type": "application/json"},
        body='{"email":"demo@dworth.local","password":"localdev-password-123"}',
    )
    print("login:", status)
    csrf = None
    for cookie in jar:
        if cookie.name == "dworth_csrf":
            csrf = cookie.value
    print("csrf cookie present:", bool(csrf))
    if csrf:
        status, body = req(
            "http://127.0.0.1:3000/api/v1/net-worth",
            headers={"X-CSRF-Token": csrf},
        )
        print("net-worth with csrf:", status, body[:400])
    status, body = req("http://127.0.0.1:3000/api/v1/net-worth")
    print("net-worth no csrf:", status, body[:200])
finally:
    for p in (fe, be):
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
