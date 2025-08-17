import duckdb
from pathlib import Path
import re

db = str(Path("warehouse/warehouse.duckdb").resolve())
sql_path = Path("sql/queries.sql")

con = duckdb.connect(db)
print("Connected to:", db)

raw = sql_path.read_text()
statements = [s.strip() for s in re.split(r";\s*(?:\n|$)", raw) if s.strip()]

for i, stmt in enumerate(statements, start=1):
    print(f"\n--- Query {i} ---")
    try:
        df = con.execute(stmt).fetchdf()
        if df.empty:
            print("(no rows)")
        else:
            print(df.head(25).to_string(index=False))
    except Exception as e:
        print("Error running statement:")
        print(stmt)
        raise
