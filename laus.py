"""Fetch and clean Local Area Unemployment Statistics (LAUS) data for the
Richmond, VA MSA from the BLS Public Data API v2.
"""

from datetime import datetime

import pandas as pd

from utils import request_with_retry

BLS_API_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"

# LAUS series IDs follow the pattern:
#   LAU + area-type code ("MT" = metropolitan statistical area)
#   + area code (state FIPS "51" for Virginia, then CBSA code "40060" for the
#     Richmond MSA, zero-padded out to 14 digits)
#   + measure code (2 digits)
# Measure code 04 = unemployed persons, 05 = employed persons. We map each
# series ID to the field name it represents rather than hardcoding order.
SERIES_IDS = {
    "LAUMT514006000000004": "unemployed",
    "LAUMT514006000000005": "employed",
}


def fetch_laus_data(api_key: str, years_back: int = 10) -> pd.DataFrame:
    """Pull the last `years_back` years of monthly unemployed/employed counts
    for the Richmond MSA and return a tidy DataFrame with a derived labor
    force and unemployment rate.
    """
    end_year = datetime.now().year
    start_year = end_year - years_back + 1

    payload = {
        "seriesid": list(SERIES_IDS.keys()),
        "startyear": str(start_year),
        "endyear": str(end_year),
        "registrationkey": api_key,
    }

    response = request_with_retry("POST", BLS_API_URL, json=payload)
    response.raise_for_status()
    result = response.json()

    if result.get("status") != "REQUEST_SUCCEEDED":
        # Covers both malformed requests and the registered-key daily query
        # limit (500/day) being exceeded -- BLS reports both through this
        # same "message" field instead of a distinct HTTP status.
        messages = "; ".join(result.get("message", [])) or "Unknown error"
        raise RuntimeError(f"BLS API request failed: {messages}")

    records = []
    for series in result["Results"]["series"]:
        field_name = SERIES_IDS[series["seriesID"]]
        for obs in series["data"]:
            if obs["period"] == "M13":  # M13 = annual average, not a real month
                continue
            if obs["value"] == "-":  # BLS placeholder for a withheld/missing month
                continue
            month = int(obs["period"][1:])  # "M01".."M12" -> 1..12
            records.append({
                "date": f"{obs['year']}-{month:02d}-01",
                "field": field_name,
                "value": float(obs["value"]),
            })

    long_df = pd.DataFrame(records)
    wide_df = long_df.pivot(index="date", columns="field", values="value").reset_index()
    wide_df["date"] = pd.to_datetime(wide_df["date"])
    wide_df = wide_df.sort_values("date").reset_index(drop=True)

    wide_df["area"] = "Richmond, VA MSA"
    wide_df["labor_force"] = wide_df["unemployed"] + wide_df["employed"]
    # Unemployment rate is calculated here from the two raw counts rather than
    # pulled as its own BLS series (measure code 03) so the whole metric is
    # derived transparently from data already in this pipeline -- one fewer
    # series to fetch, and the math is auditable instead of a black box.
    wide_df["unemployment_rate"] = (wide_df["unemployed"] / wide_df["labor_force"] * 100).round(2)

    # Nullable Int64 (not plain int) since a withheld month above leaves NaN
    # in one or both count columns for that row.
    wide_df["unemployed"] = wide_df["unemployed"].astype("Int64")
    wide_df["employed"] = wide_df["employed"].astype("Int64")
    wide_df["labor_force"] = wide_df["labor_force"].astype("Int64")

    return wide_df[["date", "area", "unemployed", "employed", "labor_force", "unemployment_rate"]]
