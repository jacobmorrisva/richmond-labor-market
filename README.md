# Richmond, VA Regional Labor Market Pipeline

A data pipeline that pulls, cleans, and exports labor market data for the
Richmond, VA metropolitan area from the U.S. Bureau of Labor Statistics.

This repo covers the full pipeline, start to finish:

```
Python (gather + clean) → SQL (storage + analysis) → Tableau (visualization)
```

Python pulls the data from BLS and writes two tidy, long-format CSVs; a
loader script puts them into a local SQLite database; a set of SQL queries
turns that raw data into actual analysis; and a Tableau Public dashboard
visualizes the results.

**[View the live dashboard on Tableau Public →](https://public.tableau.com/app/profile/jacob.morris3941/viz/RichmondVARegionalLaborMarketTrendsIndustrySnapshot2017-2026/RichmondVARegionalLaborMarketTrendsIndustrySnapshot2017-2026?publish=yes)**

## Key findings

- **Unemployment fully recovered from the pandemic, then began rising again.** The rate rose from 2.85% (2019) to 6.83% (2020), recovered below its pre-pandemic level to 2.77% by 2022, and has climbed steadily since, reaching 3.7% by mid-2026.
- **Professional and business services is the region's highest-paying broad industry**, averaging $1,809/week in the most recently disclosed quarter -- more than 3x the lowest-paying sector shown (Leisure and hospitality, $512/week).
- **Goods-producing industries are currently growing fastest** (+4.1% year-over-year employment growth), while Trade, transportation, and utilities contracted slightly (-0.7%) over the same period -- growth is not evenly distributed across Richmond's economy.
- **Employment and unemployment rose together from 2022-2024**, a counterintuitive pairing (total private employment increased from 542K to 551K while the unemployment rate also rose from 2.77% to 3.04%) that is more consistent with labor force growth outpacing job growth than with a weakening economy.
- **BLS's industry-level data becomes substantially more complete over time**: only about 38% of industry rows are suppressed for confidentiality or timing in 2022-2023, compared with roughly 99% in 2024-2025 -- recent quarters have simply not completed BLS's revision cycle yet. Broad sector-level figures remain reliable throughout; it is narrow, granular categories that take longest to disclose.

## Data sources

Both sources are free, public BLS data, chosen because together they answer
two different questions about the same regional economy: how many people are
working, and what industries they're working in.

### 1. Local Area Unemployment Statistics (LAUS)

Monthly unemployment counts for the Richmond MSA, pulled from the
[BLS Public Data API v2](https://www.bls.gov/developers/). LAUS is the
standard source for a region's headline unemployment rate over time, so it's
the natural time-series backbone for this project.

- Series pulled: unemployed persons (`LAUMT514006000000004`) and employed
  persons (`LAUMT514006000000005`)
- `labor_force` and `unemployment_rate` are calculated locally from those two
  counts rather than pulled as separate BLS series -- see the comment in
  [laus.py](laus.py) for why.
- Window: last 10 years, monthly.

### 2. Quarterly Census of Employment and Wages (QCEW)

Employment and average weekly wages by industry (NAICS) for the Richmond
MSA, pulled from BLS's [QCEW Open Data CSV files](https://www.bls.gov/cew/downloadable-data-files.htm).
QCEW is a near-complete census of covered employment (not a survey), which
makes it a strong complement to LAUS: LAUS tells you the unemployment trend,
QCEW tells you which industries actually employ people in the region and
what they pay.

- The QCEW area code for "Richmond, VA MSA" is **looked up programmatically**
  from BLS's `area_titles.csv` reference file at run time (see
  `resolve_area_code()` in [qcew.py](qcew.py)) rather than hardcoded, since
  QCEW area codes use a different numbering scheme than LAUS/Census FIPS
  codes and guessing one would risk silently pulling the wrong area.
- Rows are filtered to `own_code == 5` (private ownership). In BLS's
  per-area QCEW file, NAICS industry detail is only published for the
  private sector -- the government ownership rows and the combined
  "Total Covered" row only carry the all-industries total with no industry
  breakdown -- so private is the only slice that actually yields
  industry-level rows. The industry-code `"10"` (total, all industries)
  aggregate row is also dropped so the output is industry-level detail only.
- Window: last 5 years, all available quarters. QCEW is published on a
  roughly 5-6 month lag, so the most recent 1-2 quarters for the current year
  may not exist yet -- the script detects and skips those automatically.
- **Some rows will have `NULL` `avg_employment`/`avg_weekly_wage`.** BLS
  withholds the real figure for a lot of narrow NAICS codes in a metro this
  size to avoid revealing a specific employer's data, and it also publishes
  the region-wide total quickly while detailed private-sector industry
  figures lag a couple quarters behind. Both cases show up as a suppressed
  value in the source file, and this pipeline nulls them out rather than
  reporting a misleading `0`.
- **The table includes multiple NAICS aggregation levels at once** -- e.g.
  `4551`, `45511`, and `455110` can all be "Department stores," just at
  progressively finer granularity. Summing `avg_employment` across every row
  in a quarter will overcount. If you want a single consistent level (e.g.
  supersector only), filter `industry_code` by length/prefix downstream.

## Setup

```bash
git clone <this-repo>
cd "Richmond Labor Market"
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Get a free BLS API key at https://data.bls.gov/registrationEngine/ (only
needed for the LAUS half -- QCEW's CSV downloads don't require a key), then:

```bash
cp .env.example .env
# edit .env and paste your key in place of your_api_key_here
```

## Run

```bash
python main.py
```

This fetches both data sources and writes two CSVs to `./output/`:

| File | Columns |
|---|---|
| `richmond_unemployment.csv` | `date, area, unemployed, employed, labor_force, unemployment_rate` |
| `richmond_industry_wages.csv` | `year, quarter, area, industry_code, industry_title, avg_employment, avg_weekly_wage` |

A full run takes a few minutes -- the LAUS call is a single request, but
QCEW requires one CSV download per year/quarter combination (~20 sequential
requests), throttled with a short delay between each to be polite to BLS's
servers.

## Load into SQL

```bash
python load_to_sqlite.py
```

This applies [sql/schema.sql](sql/schema.sql) (two tables: `unemployment`
and `industry_wages`, dropped and recreated fresh each run) to a local
`richmond_labor_market.db` file, then loads the two CSVs into it. Run this
any time after `main.py` to refresh the database with the latest CSVs.

[sql/queries.sql](sql/queries.sql) has a handful of example analytical
queries against the database -- yearly unemployment trend, top-paying
industries, year-over-year industry employment growth, a join across both
tables, and a look at how much of the industry data is BLS-suppressed by
year. Run them with:

```bash
sqlite3 richmond_labor_market.db < sql/queries.sql
```

or open `richmond_labor_market.db` in a GUI tool like
[DB Browser for SQLite](https://sqlitebrowser.org/) and paste queries in
individually.

## Export query results for tools that can't connect to a database

```bash
python export_query_results.py
```

Some visualization tools (notably Tableau Public, the free version) can
only load files, not connect to a database directly. This script runs each
query in `sql/queries.sql` against `richmond_labor_market.db` and saves its
*result* as its own CSV in `./query_exports/` -- one file per query. That
distinction matters: these are the already-computed outputs of real SQL
analysis (aggregated, joined, filtered), not a raw dump of the tables, so
the analytical work still genuinely happened in SQL before a visualization
tool ever sees the file. Run this any time after `load_to_sqlite.py` to
refresh the exports with the latest data.

## Visualize in Tableau

**[View the live dashboard on Tableau Public →](https://public.tableau.com/app/profile/jacob.morris3941/viz/RichmondVARegionalLaborMarketTrendsIndustrySnapshot2017-2026/RichmondVARegionalLaborMarketTrendsIndustrySnapshot2017-2026?publish=yes)**

`richmond_labor_market_dashboard.twbx` is the packaged Tableau workbook
(source + a bundled copy of the data, so it opens standalone in Tableau
Public Desktop without needing this repo's CSVs at their original file
paths). It reads from the five files in `query_exports/`, built as five
separate data sources -- Tableau Public can only connect to files, not a
database directly, which is exactly why `export_query_results.py` exists.

The dashboard has five charts, one per exported query:

| Chart | Source CSV |
|---|---|
| Richmond, VA Unemployment Rate, 2017-2026 (line) | `01_yearly_unemployment_rate.csv` |
| Highest-Paying Industries in Richmond, VA (bar) | `02_top_paying_industries_latest_quarter.csv` |
| Fastest-Growing Industries by Employment, 2025 (bar) | `03_industry_yoy_employment_growth.csv` |
| Unemployment Rate vs. Total Employment, 2022-2024 (dual-axis line) | `04_unemployment_vs_industry_employment.csv` |
| Industry Data Availability by Year (area) | `05_industry_data_suppression_by_year.csv` |

## Notes

- The registered BLS API key allows 500 queries/day; this pipeline uses only
  1 of those per run for LAUS. QCEW downloads are plain CSV files and don't
  count against that limit.
- `output/` is gitignored -- it's regenerated data, not something to commit.
  Re-run `python main.py` any time to refresh it.
- `richmond_labor_market.db` is **not** gitignored -- unlike the raw CSVs,
  it's committed so the finished database is browsable on GitHub without
  anyone needing their own BLS API key just to see the project work.
- `query_exports/` is gitignored, same reasoning as `output/` -- it's
  entirely regeneratable from the committed database via
  `python export_query_results.py`.
- `richmond_labor_market_dashboard.twbx` **is** committed -- unlike
  `query_exports/`, it's genuine design work (chart choices, layout,
  filters) that can't be regenerated by rerunning a script.
