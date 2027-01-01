import os
import subprocess
import psycopg

print("PGPASSWORD set:", bool(os.environ.get("PGPASSWORD")))

# Check if a superuser role exists that we can authenticate as, by trying the
# admin role recorded in the project's local setup docs.
candidates = [
    {"dbname": "dworth", "user": "dworth_owner"},
    {"dbname": "postgres", "user": "dworth_owner"},
]
for kw in candidates:
    try:
        with psycopg.connect(host="localhost", port=5433, connect_timeout=3, **kw) as c:
            print("OK", kw, c.execute("select current_user, usesuper from pg_user where usename=current_user").fetchone())
    except Exception as exc:
        print("FAIL", kw, str(exc).splitlines()[0])
