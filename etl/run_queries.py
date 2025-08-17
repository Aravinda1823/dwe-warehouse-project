import duckdb
from pathlib import Path

db = str(Path("warehouse/warehouse.duckdb").resolve())
sql_path = Path("sql/queries.sql")

con = duckdb.connect(db)
print("Connected to:", db)

# Option 1: run the whole file
print("\n--- Running queries.sql ---")
print(con.sql(sql_path.read_text()))

# Option 2: run a single query with parameters (uncomment to use)
# soc = "15-1252.00"
# q = '''
# SELECT e.element_name, ROUND(AVG(f.data_value),2) AS avg_importance
# FROM fact_occupation_element f
# JOIN dim_element e USING (element_id)
# JOIN dim_occupation o USING (occupation_id)
# JOIN dim_scale s USING (scale_id)
# WHERE s.scale_name = 'Importance' AND o.soc_code = ?
# GROUP BY 1 ORDER BY 2 DESC LIMIT 10;
# '''
# print(con.execute(q, [soc]).fetchdf())
