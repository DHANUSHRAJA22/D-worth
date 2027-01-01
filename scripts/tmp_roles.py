import psycopg

with psycopg.connect(
    host="localhost", port=5433, user="dworth_owner", dbname="postgres"
) as c:
    rows = c.execute(
        "select rolname, rolsuper, rolcreatedb from pg_roles where rolname like 'dworth%'"
    ).fetchall()
    print("roles:", rows)
    print("dworth db:", c.execute("select datname from pg_database where datname like 'dworth%'").fetchall())
