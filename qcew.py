"""Fetch and clean Quarterly Census of Employment and Wages (QCEW) data for
the Richmond, VA MSA from BLS's public CSV download API (no key required).
"""

import io
import time
from datetime import datetime

import pandas as pd

from utils import request_with_retry

AREA_TITLES_URL = "https://data.bls.gov/cew/doc/titles/area/area_titles.csv"
INDUSTRY_TITLES_URL = "https://data.bls.gov/cew/doc/titles/industry/industry_titles.csv"
QCEW_CSV_URL = "https://data.bls.gov/cew/data/api/{year}/{quarter}/area/{area_code}.csv"

# BLS asks API consumers to identify themselves in the User-Agent header.
REQUEST_HEADERS = {"User-Agent": "richmond-labor-market-pipeline (student portfolio project)"}


def resolve_area_code(target_title: str = "Richmond, VA") -> str:
    """Look up the QCEW area code for the Richmond, VA MSA from BLS's official
    area_titles.csv instead of hardcoding a guessed code. QCEW area codes are
    a separate scheme from LAUS/Census FIPS codes, so this lookup is the only
    reliable way to get the right one.
    """
    response = request_with_retry("GET", AREA_TITLES_URL, headers=REQUEST_HEADERS)
    response.raise_for_status()

    titles_df = pd.read_csv(io.StringIO(response.text))
    titles_df.columns = [c.strip().lower() for c in titles_df.columns]
    # area_titles.csv contains some genuine duplicate rows (same area_fips and
    # area_title repeated) -- dedupe before matching so that doesn't look like
    # a real ambiguity.
    titles_df = titles_df.drop_duplicates(subset=["area_fips", "area_title"])

    matches = titles_df[
        titles_df["area_title"].str.contains(target_title, case=False, na=False)
        & titles_df["area_title"].str.contains("MSA", case=False, na=False)
    ]

    if matches.empty:
        raise ValueError(
            f"No QCEW area found matching '{target_title}' + 'MSA'. "
            f"Check {AREA_TITLES_URL} manually and update the search term."
        )

    if len(matches) > 1:
        # Narrow to an exact "Richmond, VA MSA" title if the broader match
        # pulled in something else (e.g. a differently-worded historical area).
        exact = matches[matches["area_title"].str.strip().str.lower() == f"{target_title} msa".lower()]
        if len(exact) == 1:
            matches = exact
        else:
            candidates = matches[["area_fips", "area_title"]].to_string(index=False)
            raise ValueError(
                f"Multiple QCEW areas matched '{target_title}' + 'MSA', couldn't "
                f"disambiguate automatically. Candidates:\n{candidates}"
            )

    area_code = str(matches.iloc[0]["area_fips"]).strip()
    area_title = matches.iloc[0]["area_title"]
    print(f"  Resolved QCEW area: {area_title} (code {area_code})")
    return area_code


def fetch_qcew_quarter(area_code: str, year: int, quarter: int) -> pd.DataFrame | None:
    url = QCEW_CSV_URL.format(year=year, quarter=quarter, area_code=area_code)
    response = request_with_retry("GET", url, headers=REQUEST_HEADERS)

    if response.status_code == 404:
        # QCEW is published on a lag (roughly 5-6 months), so recent quarters
        # for the current year may not exist yet -- this is expected, not an error.
        return None
    response.raise_for_status()

    df = pd.read_csv(io.StringIO(response.text))
    df.columns = [c.strip().lower() for c in df.columns]
    return df


def fetch_qcew_data(area_code: str, years_back: int = 5) -> pd.DataFrame:
    end_year = datetime.now().year
    start_year = end_year - years_back + 1

    frames = []
    for year in range(start_year, end_year + 1):
        for quarter in (1, 2, 3, 4):
            df = fetch_qcew_quarter(area_code, year, quarter)
            if df is None:
                print(f"  {year} Q{quarter}: not yet published, skipping")
            else:
                print(f"  {year} Q{quarter}: {len(df)} rows")
                frames.append(df)
            time.sleep(0.5)  # be polite to BLS's server across ~20 sequential requests

    if not frames:
        raise RuntimeError("No QCEW data retrieved for any requested year/quarter.")

    raw = pd.concat(frames, ignore_index=True)
    return clean_qcew_data(raw)


def fetch_industry_titles() -> pd.DataFrame:
    """The per-area QCEW CSV only has numeric industry_code values, so titles
    have to be joined in from this separate BLS reference file.
    """
    response = request_with_retry("GET", INDUSTRY_TITLES_URL, headers=REQUEST_HEADERS)
    response.raise_for_status()

    titles_df = pd.read_csv(io.StringIO(response.text))
    titles_df.columns = [c.strip().lower() for c in titles_df.columns]
    titles_df["industry_code"] = titles_df["industry_code"].astype(str).str.strip()
    return titles_df[["industry_code", "industry_title"]]


def clean_qcew_data(raw: pd.DataFrame) -> pd.DataFrame:
    # own_code 5 = Private ownership. In this per-area QCEW file, NAICS
    # industry detail is only published for the private sector -- federal/
    # state/local government rows (own_code 1/2/3) and the combined "Total
    # Covered" row (own_code 0) only carry the industry_code "10" (all
    # industries) aggregate, with no industry breakdown. So Private is the
    # only ownership slice that actually gives industry-level rows.
    df = raw[raw["own_code"].astype(str) == "5"].copy()

    # industry_code "10" is the total-all-industries aggregate for the whole
    # area, not an industry itself, so it's dropped from the industry-level
    # output per the pipeline spec.
    df = df[df["industry_code"].astype(str) != "10"]

    # The quarterly CSV gives three monthly employment levels rather than a
    # single quarterly figure; average them for a quarter-level employment count.
    df["avg_employment"] = df[["month1_emplvl", "month2_emplvl", "month3_emplvl"]].mean(axis=1).round(0)

    # Any non-blank disclosure_code ("N" for confidentiality suppression, "-"
    # for narrow industries with no real figure yet, etc.) means the value in
    # the raw file is a 0 placeholder, not a real number -- every genuinely
    # disclosed figure in this data has a blank disclosure_code. That
    # placeholder shows up heavily in the most recent 1-2 quarters too, since
    # BLS publishes the region-wide total quickly but detailed private-sector
    # industry figures lag behind and are only filled in on a later revision.
    # Null these out instead of leaving them as a misleading literal zero.
    suppressed = df["disclosure_code"].notna()
    df.loc[suppressed, ["avg_employment", "avg_wkly_wage"]] = pd.NA

    titles_df = fetch_industry_titles()
    df = df.merge(titles_df, on="industry_code", how="left")
    # BLS's reference titles repeat the code inline, e.g. "NAICS 611
    # Educational services" or "1011 Natural resources and mining" -- strip
    # that prefix so industry_title is just the readable name.
    df["industry_title"] = df.apply(
        lambda row: row["industry_title"].removeprefix(f"NAICS {row['industry_code']} ")
        .removeprefix(f"{row['industry_code']} ")
        if pd.notna(row["industry_title"]) else row["industry_title"],
        axis=1,
    )

    df = df.rename(columns={"qtr": "quarter", "avg_wkly_wage": "avg_weekly_wage"})
    df["area"] = "Richmond, VA MSA"

    return df[[
        "year", "quarter", "area", "industry_code", "industry_title",
        "avg_employment", "avg_weekly_wage",
    ]].sort_values(["year", "quarter", "industry_code"]).reset_index(drop=True)
