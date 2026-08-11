"""Load the tidy CSVs from ./output into a local SQLite database, applying
sql/schema.sql first so the tables get explicit types and primary keys
instead of whatever pandas would infer on its own.

Run this after main.py has produced output/richmond_unemployment.csv and
output/richmond_industry_wages.csv.
"""

import sqlite3
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"
DB_PATH = PROJECT_ROOT / "richmond_labor_market.db"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"


def main():
    unemployment_csv = OUTPUT_DIR / "richmond_unemployment.csv"
    industry_csv = OUTPUT_DIR / "richmond_industry_wages.csv"
    for path in (unemployment_csv, industry_csv):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run `python main.py` first to generate the CSVs.")

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA_PATH.read_text())

        unemployment_df = pd.read_csv(unemployment_csv)
        unemployment_df.to_sql("unemployment", conn, if_exists="append", index=False)

        industry_df = pd.read_csv(industry_csv)
        industry_df.to_sql("industry_wages", conn, if_exists="append", index=False)

        conn.commit()
    finally:
        conn.close()

    print(f"Loaded {len(unemployment_df)} unemployment rows and {len(industry_df)} industry rows into {DB_PATH}")


if __name__ == "__main__":
    main()
