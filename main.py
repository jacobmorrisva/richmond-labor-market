"""Pipeline entry point: pull LAUS unemployment data and QCEW industry
employment/wage data for the Richmond, VA MSA and write two tidy CSVs to
./output, ready for the SQL loading stage.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

from laus import fetch_laus_data
from qcew import fetch_qcew_data, resolve_area_code

OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def main():
    load_dotenv()
    api_key = os.getenv("BLS_API_KEY")
    if not api_key:
        raise SystemExit(
            "Missing BLS_API_KEY. Copy .env.example to .env and add your free "
            "key from https://data.bls.gov/registrationEngine/"
        )

    OUTPUT_DIR.mkdir(exist_ok=True)

    print("Fetching LAUS unemployment data (last 10 years, monthly)...")
    unemployment_df = fetch_laus_data(api_key, years_back=10)
    unemployment_path = OUTPUT_DIR / "richmond_unemployment.csv"
    unemployment_df.to_csv(unemployment_path, index=False)
    print(f"  Saved {len(unemployment_df)} rows -> {unemployment_path}\n")

    print("Resolving QCEW area code for Richmond, VA MSA...")
    area_code = resolve_area_code()

    print("Fetching QCEW industry employment & wages (last 5 years, quarterly)...")
    industry_df = fetch_qcew_data(area_code, years_back=5)
    industry_path = OUTPUT_DIR / "richmond_industry_wages.csv"
    industry_df.to_csv(industry_path, index=False)
    print(f"  Saved {len(industry_df)} rows -> {industry_path}\n")

    print("Done. CSVs are ready in ./output for the SQL loading stage.")


if __name__ == "__main__":
    main()
