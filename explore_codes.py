import duckdb
from pathlib import Path

db = str(Path("warehouse/warehouse.duckdb").resolve())
con = duckdb.connect(db)

df = con.execute("""
    SELECT soc_code, title
    FROM dim_occupation
    WHERE soc_code IS NOT NULL
    LIMIT 25;
""").fetchdf()

print(df.to_string(index=False))
