import subprocess, glob, os

pg_paths = glob.glob("C:/**/pg_ctl.exe", recursive=True)[:10]
print("pg_ctl locations:", pg_paths)
pg_bin_path = pg_paths[0] if pg_paths else None
if pg_bin_path:
    pg_bin_dir = os.path.dirname(pg_bin_path)
    print("PG bin dir:", pg_bin_dir)
    # Start postgres
    result = subprocess.run(
        [
            pg_bin_path,
            "-D",
            "C:\\Users\\rdhan\\Documents\\D-worth\\backend\\alembic\\versions",
            "-o",
            "-p 5433",
            "-l",
            "C:\\Users\\rdhan\\Documents\\D-worth\\backend\\pg.log",
            "start",
        ],
        capture_output=True,
        text=True,
        shell=True,
    )
    print(result.stdout)
    print(result.stderr)
    print("Return code:", result.returncode)
