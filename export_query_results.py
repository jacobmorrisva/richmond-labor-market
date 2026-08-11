"""Run every query in sql/queries.sql against richmond_labor_market.db and
save each result as its own CSV in ./query_exports.

This exists for visualization tools that can't connect to a database
directly (e.g. Tableau Public, which only accepts files) -- each exported
CSV is the already-computed RESULT of a SQL query (aggregated, joined,
etc.), not a raw table dump, so the analysis still genuinely happened in
SQL before the file ever reaches the visualization tool.

Run this any time after load_to_sqlite.py to refresh the exports with
whatever's currently in the database. It reads the queries straight from
sql/queries.sql rather than duplicating them here, so editing a query there
is all that's needed to change what gets exported.
"""

import sqlite3
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent
DB_PATH = PROJECT_ROOT / "richmond_labor_market.db"
QUERIES_PATH = PROJECT_ROOT / "sql" / "queries.sql"
EXPORT_DIR = PROJECT_ROOT / "query_exports"

# One filename per query in sql/queries.sql, in the same order they appear.
OUTPUT_FILENAMES = [
    "01_yearly_unemployment_rate.csv",
    "02_top_paying_industries_latest_quarter.csv",
    "03_industry_yoy_employment_growth.csv",
    "04_unemployment_vs_industry_employment.csv",
    "05_industry_data_suppression_by_year.csv",
]


def split_queries(sql_text: str) -> list[str]:
    # Splitting on ";" is safe here since none of these queries have a
    # semicolon inside a string literal or subquery.
    statements = [s.strip() for s in sql_text.split(";")]
    return [s for s in statements if "select" in s.lower()]


def main():
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run `python load_to_sqlite.py` first.")

    queries = split_queries(QUERIES_PATH.read_text())
    if len(queries) != len(OUTPUT_FILENAMES):
        raise SystemExit(
            f"Found {len(queries)} queries in {QUERIES_PATH} but "
            f"{len(OUTPUT_FILENAMES)} filenames are configured in this "
            f"script -- update OUTPUT_FILENAMES to match."
        )

    EXPORT_DIR.mkdir(exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    try:
        for query, filename in zip(queries, OUTPUT_FILENAMES):
            df = pd.read_sql_query(query, conn)
            df.to_csv(EXPORT_DIR / filename, index=False)
            print(f"  {filename}: {len(df)} rows")
    finally:
        conn.close()

    print(f"Done. {len(OUTPUT_FILENAMES)} CSVs written to {EXPORT_DIR}")


if __name__ == "__main__":
    main()
