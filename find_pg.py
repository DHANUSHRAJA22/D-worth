import glob, os

pg_paths = glob.glob("C:/Users/rdhan/**/PG_VERSION", recursive=True)[:10]
print("Found PG data directories:")
for pg_data_path in pg_paths:
    pg_data_dir = os.path.dirname(pg_data_path)
    print(f"  {pg_data_dir}")
