# Data Warehouse Exercise – O*NET  

This project sets up a small warehouse using **DuckDB** to load and analyze occupation data from the O*NET database.  
It’s based on the candidate technical activity PDF and shows how raw text data can be cleaned, loaded into a star schema, and queried for analysis.  

---

## Project Layout
```
dwe_warehouse_project/
│
├── etl.py               # ETL script to create schema and load data
├── run_queries.py       # Runs example queries and prints results
├── explore_codes.py     # Quick utility to browse SOC codes & occupations
│
├── sql/
│   └── queries.sql      # SQL queries for analysis
│
├── warehouse/
│   └── warehouse.duckdb # DuckDB database file (created after ETL runs)
│
├── raw/                 # Raw O*NET text data (input files go here)
│
├── README.md
└── requirements.txt
```

---

## Setup

1. Clone the repo and create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate   # Linux/Mac
   .\.venv\Scripts\activate    # Windows
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Place the O*NET `.txt` data files inside the `raw/` folder.  
   Example: `Occupation Data.txt`, `Element Data.txt`, etc.

---

## Running the ETL

```bash
python etl.py
```

- Creates the DuckDB file (`warehouse/warehouse.duckdb`)  
- Builds the schema (dimensions + fact table)  
- Cleans and loads the raw text data into the star schema  

You should see logs like *"Schema created"*, *"Loaded occupations"*, *"Inserted fact records"*.  

---

## Exploring Occupations

To browse available occupations and SOC codes:

```bash
python explore_codes.py
```

This prints out codes + titles that you can use in queries.

---

## Running Queries

```bash
python run_queries.py
```

This will execute the sample queries in `sql/queries.sql`.  
Examples included:
1. Top 10 important elements for a given occupation  
2. Compare two occupations side by side  
3. Average importance of elements grouped by major SOC  

---

## Notes

- The schema follows a simple star design:  
  `fact_occupation_element` links `dim_occupation`, `dim_element`, and `dim_scale`.  
- Queries can be customized by editing `sql/queries.sql`.  
- Right now results just print to console, but it’s easy to extend with CSV exports or charts if needed.  

---

## Next Steps (if I had more time)

- Add CSV output for query results  
- Simple charts for comparison (bar/heatmap)  
- Wrap ETL + queries into a single pipeline script  
