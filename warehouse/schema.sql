-- DDL for DuckDB Warehouse

CREATE TABLE IF NOT EXISTS dim_occupation (
  occupation_id INTEGER PRIMARY KEY,
  soc_code      TEXT,
  title         TEXT,
  description   TEXT,
  major_group   TEXT
);

CREATE TABLE IF NOT EXISTS dim_element (
  element_id    INTEGER PRIMARY KEY,
  element_type  TEXT,   -- e.g., 'skill','knowledge','ability'
  element_name  TEXT,
  description   TEXT
);

CREATE TABLE IF NOT EXISTS dim_scale (
  scale_id    INTEGER PRIMARY KEY,
  scale_name  TEXT,     -- e.g., 'Importance','Level'
  scale_min   DOUBLE,
  scale_max   DOUBLE,
  description TEXT
);

CREATE TABLE IF NOT EXISTS fact_occupation_element (
  occupation_id INTEGER REFERENCES dim_occupation(occupation_id),
  element_id    INTEGER REFERENCES dim_element(element_id),
  scale_id      INTEGER REFERENCES dim_scale(scale_id),
  data_value    DOUBLE,
  sample_size   INTEGER,
  source_year   INTEGER,
  PRIMARY KEY (occupation_id, element_id, scale_id, source_year)
);
