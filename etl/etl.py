"""
ETL for O*NET -> DuckDB Warehouse (robust & headerless-safe)

Creates:
  warehouse/warehouse.duckdb
  warehouse/validation_report.json

Run (Windows PowerShell):
  .\.venv\Scripts\python.exe etl\etl.py
"""

from pathlib import Path
import json
import re
import pandas as pd
import duckdb

# ---------------- Paths ----------------
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data_raw"
DB_PATH = ROOT / "warehouse" / "warehouse.duckdb"
SCHEMA_SQL_PATH = ROOT / "warehouse" / "schema.sql"

# ---------------- Helpers ----------------
TABNL_RE = re.compile(r"[\t\r\n]+")
SOC_PATTERN = re.compile(r"^\d{2}-\d{4}\.\d{2}$")
SCALE_CODE_MAP = {"IM": "Importance", "LV": "Level"}

def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df

def clean_str_series(s: pd.Series) -> pd.Series:
    s = s.fillna("")
    s = s.astype(str)
    s = s.apply(lambda x: TABNL_RE.sub(" ", x))
    s = s.str.replace(r"\s+", " ", regex=True).str.strip()
    return s.replace({"": None})

def looks_like_soc(x: str | None) -> bool:
    return bool(x) and bool(SOC_PATTERN.match(x))

def coerce_soc(x: str | None) -> str | None:
    if not x:
        return None
    if looks_like_soc(x):
        return x
    digits = re.sub(r"\D", "", x)
    if len(digits) == 8:  # 15125200 -> 15-1252.00
        return f"{digits[:2]}-{digits[2:6]}.{digits[6:]}"
    return None

def _sniff_header_and_sep(path: Path):
    text = path.read_text(errors="ignore")
    lines = text.splitlines()
    first = lines[0] if lines else ""
    sep = "\t" if ("\t" in first and "|" not in first) else "|"
    headerless = not re.search(r"[A-Za-z]", first)
    field_count = len(first.split(sep)) if first else 0
    return sep, headerless, field_count

def load_delimited(path: Path) -> pd.DataFrame:
    sep, headerless, field_count = _sniff_header_and_sep(path)
    if headerless:
        names = [f"col{i+1}" for i in range(max(field_count, 1))]
        return pd.read_csv(path, sep=sep, engine="python", dtype=str,
                           header=None, names=names, na_values=["", "NA", "N/A"])
    else:
        return pd.read_csv(path, sep=sep, engine="python", dtype=str,
                           na_values=["", "NA", "N/A"])

# ---------------- Start: connect & schema ----------------
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
con = duckdb.connect(str(DB_PATH))

if not SCHEMA_SQL_PATH.exists():
    raise FileNotFoundError(f"Missing schema.sql at {SCHEMA_SQL_PATH}")

schema_sql = SCHEMA_SQL_PATH.read_text()
con.execute(schema_sql)
print("Schema created/ensured.")

# --- Clear child facts first to avoid FK violations while rebuilding dims ---
con.execute("DELETE FROM fact_occupation_element")


# ---------------- Discover raw files ----------------
RAW_DIR.mkdir(parents=True, exist_ok=True)
txt_files = {p.name: p for p in RAW_DIR.glob("*.txt")}
print(f"Found {len(txt_files)} raw .txt files:", list(txt_files.keys()))

# Specific file handles
occ_meta_file = next((p for n,p in txt_files.items() if "occupation level metadata" in n.lower()), None)
occ_file = occ_meta_file or next((p for n,p in txt_files.items() if "occup" in n.lower()), None)

skills_file    = next((p for n,p in txt_files.items() if "skill"   in n.lower()), None)
knowledge_file = next((p for n,p in txt_files.items() if "know"    in n.lower()), None)
abilities_file = next((p for n,p in txt_files.items() if "abilit"  in n.lower()), None)
scales_file    = next((p for n,p in txt_files.items() if "scale"   in n.lower()), None)

# ---------------- dim_occupation ----------------
def load_occ_title_map() -> pd.DataFrame:
    """
    Returns a mapping of soc_code -> title using Occupation Level Metadata if present.
    """
    if occ_meta_file is None:
        return pd.DataFrame(columns=["soc_code","title"])
    df = load_delimited(occ_meta_file)
    df = normalize_columns(df)
    # Typical headers: 'o*net-soc_code', 'title', 'description'
    soc_col = next((c for c in df.columns if "soc" in c), None)
    title_col = "title" if "title" in df.columns else None
    if soc_col is None or title_col is None:
        return pd.DataFrame(columns=["soc_code","title"])
    out = pd.DataFrame({
        "soc_code": clean_str_series(df[soc_col]).apply(coerce_soc),
        "title": clean_str_series(df[title_col]),
    })
    out = out[out["soc_code"].apply(looks_like_soc)].drop_duplicates(subset=["soc_code"])
    return out

def build_dim_occupation(path: Path | None) -> pd.DataFrame:
    if path is None:
        return pd.DataFrame(columns=["occupation_id","soc_code","title","description","major_group"])

    df = load_delimited(path)
    df = normalize_columns(df)
    print("Occupation raw columns:", list(df.columns))

    soc_col = next((c for c in df.columns if c in (
        "onetsoc_code","onetsoc","soc_code","o*net-soc_code","o*net_soc_code","soc","code")), None)
    title_col = next((c for c in df.columns if c in ("title","occupation","name","preferred_label","display_name")), None)
    desc_col  = next((c for c in df.columns if c in ("description","desc","definition","short_description","long_description")), None)

    if soc_col is None and "col1" in df.columns:
        soc_col = "col1"
    if title_col is None and "col2" in df.columns:
        title_col = "col2"

    out = pd.DataFrame()
    out["soc_code"]    = clean_str_series(df[soc_col]) if soc_col in df.columns else None
    out["title"]       = clean_str_series(df[title_col]) if title_col in df.columns else None
    out["description"] = clean_str_series(df[desc_col]) if (desc_col and desc_col in df.columns) else None

    # Normalize
    out["soc_code"] = out["soc_code"].apply(coerce_soc)
    out["major_group"] = out["soc_code"].apply(lambda s: s[:2] if looks_like_soc(s) else None)

    # Keep valid SOCs
    out = out[out["soc_code"].apply(looks_like_soc)]
    out = out.drop_duplicates(subset=["soc_code"]).reset_index(drop=True)

    # FORCE-FILL TITLES from Occupation Level Metadata if missing
    title_map = load_occ_title_map()
    if not title_map.empty:
        out = out.merge(title_map, on="soc_code", how="left", suffixes=("", "_meta"))
        out["title"] = out["title"].fillna(out["title_meta"])
        out = out.drop(columns=[c for c in out.columns if c.endswith("_meta")])

    out.insert(0, "occupation_id", out.index + 1)
    print(f"Cleaned occupations kept {len(out)} rows with valid SOC.")
    return out[["occupation_id","soc_code","title","description","major_group"]]

occ_dim = build_dim_occupation(occ_file)
con.execute("DELETE FROM dim_occupation")
if not occ_dim.empty:
    con.execute("INSERT INTO dim_occupation SELECT * FROM occ_dim")
print(f"Loaded dim_occupation: {len(occ_dim)} rows (from {occ_file.name if occ_file else 'n/a'})")

# ---------------- dim_scale ----------------
if scales_file is not None:
    scales = load_delimited(scales_file)
    scales = normalize_columns(scales)
    scales = scales.reset_index(drop=True)
    scales["scale_id"] = scales.index + 1

    keep = ["scale_id","scale_name","scale_min","scale_max","description"]
    for k in keep:
        if k not in scales.columns:
            scales[k] = None
    for c in ("scale_name","description"):
        if c in scales.columns:
            scales[c] = clean_str_series(scales[c])
    scales_dim = scales[keep].copy()
else:
    scales_dim = pd.DataFrame({
        "scale_id":[1,2],
        "scale_name":["Importance","Level"],
        "scale_min":[0.0,0.0],
        "scale_max":[100.0,7.0],
        "description":["Default importance 0–100","Default level 0–7"]
    })
con.execute("DELETE FROM dim_scale")
con.execute("INSERT INTO dim_scale SELECT * FROM scales_dim")
print(f"Loaded dim_scale: {len(scales_dim)} rows")

# ---------------- dim_element ----------------
def build_element_dim() -> pd.DataFrame:
    frames: list[pd.DataFrame] = []

    def add(path: Path | None, element_type: str | None):
        if path is None:
            return
        df = load_delimited(path)
        df = normalize_columns(df)
        name_col = next((c for c in df.columns if c in (
            "name","element_name","content","descriptor","element","label","skill")), None)
        if name_col is None:
            name_col = "col2" if "col2" in df.columns else df.columns[0]
        desc_col = next((c for c in df.columns if c in ("description","desc","definition")), None)

        sub = pd.DataFrame({
            "element_type": element_type,
            "element_name": clean_str_series(df[name_col])
        })
        sub["description"] = clean_str_series(df[desc_col]) if (desc_col and desc_col in df.columns) else None
        frames.append(sub)

    add(skills_file, "skill")
    add(knowledge_file, "knowledge")
    add(abilities_file, "ability")

    if not frames:
        return pd.DataFrame(columns=["element_id","element_type","element_name","description"])

    all_elems = pd.concat(frames, ignore_index=True)
    all_elems = all_elems.dropna(subset=["element_name"]).drop_duplicates()
    all_elems = all_elems.reset_index(drop=True)
    all_elems["element_id"] = all_elems.index + 1
    return all_elems[["element_id","element_type","element_name","description"]]

elem_dim = build_element_dim()
con.execute("DELETE FROM dim_element")
if not elem_dim.empty:
    con.execute("INSERT INTO dim_element SELECT * FROM elem_dim")
print(f"Loaded dim_element: {len(elem_dim)} rows")

if elem_dim.empty:
    print("dim_element empty; deriving from fact-like files.")
    derived = []
    for p in RAW_DIR.glob("*.txt"):
        try:
            df = load_delimited(p)
            df = normalize_columns(df)
            if "element_name" in df.columns:
                series = clean_str_series(df["element_name"])
            elif "col2" in df.columns:
                series = clean_str_series(df["col2"])
            else:
                continue
            sub = pd.DataFrame({"element_type": None, "element_name": series, "description": None})
            derived.append(sub)
        except Exception:
            pass
    if derived:
        tmp = pd.concat(derived, ignore_index=True).dropna(subset=["element_name"]).drop_duplicates()
        tmp = tmp.reset_index(drop=True)
        tmp["element_id"] = tmp.index + 1
        elem_dim = tmp[["element_id","element_type","element_name","description"]]
        con.execute("INSERT INTO dim_element SELECT * FROM elem_dim")
        print(f"Derived dim_element: {len(elem_dim)} rows")

# ---------------- fact_occupation_element ----------------
occ_lookup   = con.execute("SELECT occupation_id, soc_code FROM dim_occupation").fetchdf()
elem_lookup  = con.execute("SELECT element_id, element_name FROM dim_element").fetchdf()
scale_lookup = con.execute("SELECT scale_id, scale_name FROM dim_scale").fetchdf()

def map_occ_id(raw_soc: str | None):
    soc = coerce_soc(raw_soc)
    if not soc:
        return None
    hit = occ_lookup[occ_lookup["soc_code"] == soc]
    return int(hit["occupation_id"].iloc[0]) if len(hit) else None

def build_fact_from_file(path: Path | None) -> pd.DataFrame | None:
    if path is None:
        return None
    df = load_delimited(path)
    df = normalize_columns(df)

    soc_col   = next((c for c in df.columns if c.startswith("onet") or "soc" in c or c == "col1"), None)
    name_col  = next((c for c in df.columns if c in ("name","element_name","content","descriptor","element","label","skill") or c == "col2"), None)
    value_col = next((c for c in df.columns if c in ("data_value","value","score","scaled_value","percent") or c == "col3"), None)
    scale_col = next((c for c in df.columns if c in ("scale","scale_name","scale_id")), None)
    year_col  = next((c for c in df.columns if "year" in c), None)

    if not (soc_col and name_col and value_col):
        return None

    soc_series   = clean_str_series(df[soc_col]).apply(coerce_soc)
    name_series  = clean_str_series(df[name_col])
    value_series = pd.to_numeric(df[value_col], errors="coerce")
    scale_name   = clean_str_series(df[scale_col]) if scale_col else pd.Series(["Importance"]*len(df))
    scale_name   = scale_name.map(lambda x: SCALE_CODE_MAP.get(x, x))

    # year: explicit column -> numeric; else Date; else 0
    if year_col:
        year_series = pd.to_numeric(df[year_col], errors="coerce")
    else:
        year_series = None
        if "date" in df.columns:
            date_series = clean_str_series(df["date"])
            year_series = pd.to_numeric(date_series.str.extract(r"(\d{4})", expand=False), errors="coerce")
    if year_series is None:
        year_series = pd.Series([0] * len(df))
    else:
        year_series = year_series.fillna(0)

    tmp = pd.DataFrame({
        "soc_code": soc_series,
        "element_name": name_series,
        "data_value": value_series,
        "scale_name": scale_name,
        "source_year": year_series
    })

    tmp["occupation_id"] = tmp["soc_code"].apply(map_occ_id)
    tmp = tmp.merge(elem_lookup, on="element_name", how="left")
    tmp = tmp.merge(scale_lookup, on="scale_name", how="left")

    keep = ["occupation_id","element_id","scale_id","data_value","source_year"]
    tmp = tmp[keep]
    tmp = tmp.dropna(subset=["occupation_id","element_id","scale_id"])
    tmp["data_value"]  = pd.to_numeric(tmp["data_value"], errors="coerce")
    tmp["source_year"] = pd.to_numeric(tmp["source_year"], errors="coerce").fillna(0)
    tmp["sample_size"] = None
    return tmp

# ---------------- Build facts from available files ----------------
fact_parts = []
for candidate in (skills_file, knowledge_file, abilities_file):
    part = build_fact_from_file(candidate)
    if part is not None and not part.empty:
        fact_parts.append(part)

# If none came from S/K/A, try any other tab/pipe file
if not fact_parts:
    for p in RAW_DIR.glob("*.txt"):
        part = build_fact_from_file(p)
        if part is not None and not part.empty:
            fact_parts.append(part)

# Combine to a single DataFrame
if fact_parts:
    fact = pd.concat(fact_parts, ignore_index=True)
else:
    fact = pd.DataFrame(columns=["occupation_id","element_id","scale_id","data_value","source_year","sample_size"])

# ---- Aggregate/deduplicate on the primary key ----
if not fact.empty:
    fact["data_value"]  = pd.to_numeric(fact["data_value"], errors="coerce")
    fact["source_year"] = pd.to_numeric(fact["source_year"], errors="coerce").fillna(0).astype(int)

    before = len(fact)
    fact = (
        fact.groupby(["occupation_id","element_id","scale_id","source_year"], as_index=False)
            .agg(
                data_value=("data_value", "mean"),     # average duplicates
                sample_size=("sample_size", "max")     # keep max if present
            )
    )
    after = len(fact)
    print(f"Deduplicated facts: {before} -> {after} rows (grouped by occ, elem, scale, year).")

# --------- Insert into DuckDB with explicit CAST/COALESCE ----------
con.execute("DELETE FROM fact_occupation_element")
if not fact.empty:
    con.register("fact_df", fact)
    con.execute("""
        INSERT INTO fact_occupation_element
            (occupation_id, element_id, scale_id, data_value, source_year, sample_size)
        SELECT
            occupation_id,
            element_id,
            scale_id,
            CAST(data_value AS DOUBLE),
            CAST(COALESCE(source_year, 0) AS INTEGER),
            sample_size
        FROM fact_df
    """)
    con.unregister("fact_df")
print(f"Loaded fact_occupation_element: {0 if fact.empty else len(fact)} rows")

# ---------------- Validations ----------------
issues: dict[str,int] = {}

issues["fact_null_keys"] = int(con.execute("""
SELECT COUNT(*) FROM fact_occupation_element
WHERE occupation_id IS NULL OR element_id IS NULL OR scale_id IS NULL
""").fetchone()[0])

issues["value_out_of_range"] = int(con.execute("""
WITH rng AS (
  SELECT f.*, s.scale_min, s.scale_max
  FROM fact_occupation_element f
  JOIN dim_scale s USING (scale_id)
)
SELECT COUNT(*) FROM rng
WHERE data_value IS NOT NULL
  AND (data_value < scale_min OR data_value > scale_max)
""").fetchone()[0])

issues["duplicate_pk_rows"] = int(con.execute("""
SELECT COUNT(*) FROM (
  SELECT occupation_id, element_id, scale_id, COALESCE(source_year,-1) y, COUNT(*) c
  FROM fact_occupation_element
  GROUP BY 1,2,3,4
  HAVING COUNT(*) > 1
)
""").fetchone()[0])

issues["orphan_foreign_keys"] = int(con.execute("""
SELECT COUNT(*) FROM fact_occupation_element f
LEFT JOIN dim_occupation o ON o.occupation_id = f.occupation_id
LEFT JOIN dim_element e    ON e.element_id    = f.element_id
LEFT JOIN dim_scale s      ON s.scale_id      = f.scale_id
WHERE o.occupation_id IS NULL OR e.element_id IS NULL OR s.scale_id IS NULL
""").fetchone()[0])

# Save report
report_path = ROOT / "warehouse" / "validation_report.json"
report_path.write_text(json.dumps(issues, indent=2))

print("Validation summary:", issues)
print(f"Wrote validation report -> {report_path}")
print(f"Warehouse DB -> {DB_PATH}")
