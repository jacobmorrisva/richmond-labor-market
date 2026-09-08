-- Example analytical queries against richmond_labor_market.db.
-- Run with: sqlite3 richmond_labor_market.db < sql/queries.sql
-- or paste individual queries into a SQLite GUI (e.g. DB Browser for SQLite).


-- 1. Average unemployment rate by year -- the basic trend line for the region.
SELECT
    strftime('%Y', date) AS year,
    ROUND(AVG(unemployment_rate), 2) AS avg_unemployment_rate
FROM unemployment
GROUP BY year
ORDER BY year;


-- 2. Top 10 highest-paying industries in the most recent quarter that
--    actually has disclosed wage data. Note this is NOT simply the latest
--    quarter in the table: BLS publishes the region's total employment
--    quickly, but detailed private-sector industry figures lag a couple
--    quarters behind and show up as suppressed ("-") until then -- query 5
--    below quantifies that lag. DISTINCT because the same industry can
--    appear under multiple industry_codes at different NAICS precision
--    levels (e.g. "Department stores" at the 4-, 5-, and 6-digit level all
--    at once, with identical figures since there's no further breakdown) --
--    without it, tools that group only by industry_title (like Tableau)
--    would silently sum those duplicates into an inflated total.
SELECT DISTINCT
    industry_title,
    avg_weekly_wage,
    avg_employment
FROM industry_wages
WHERE (year, quarter) = (
    SELECT year, quarter FROM industry_wages
    WHERE avg_weekly_wage IS NOT NULL AND avg_weekly_wage > 0
    ORDER BY year DESC, quarter DESC LIMIT 1
)
  AND avg_weekly_wage IS NOT NULL
ORDER BY avg_weekly_wage DESC
LIMIT 10;


-- 3. Industries with the largest year-over-year employment growth
--    (same quarter, one year apart), using a self-join.
SELECT
    curr.industry_title,
    curr.year,
    curr.quarter,
    prior.avg_employment AS employment_prior_year,
    curr.avg_employment AS employment_current_year,
    ROUND(100.0 * (curr.avg_employment - prior.avg_employment) / prior.avg_employment, 1) AS pct_change
FROM industry_wages curr
JOIN industry_wages prior
    ON curr.industry_code = prior.industry_code
    AND curr.quarter = prior.quarter
    AND curr.year = prior.year + 1
WHERE curr.avg_employment IS NOT NULL
  AND prior.avg_employment IS NOT NULL
  AND prior.avg_employment > 0
  AND curr.year = (SELECT MAX(year) FROM industry_wages)
ORDER BY pct_change DESC
LIMIT 10;


-- 4. Correlate the labor market's two data sources: for each year, show the
--    average unemployment rate alongside total private employment (summed
--    across industries) in Q4 of that year.
--    industry_code IN ('101','102') restricts to the two supersectors
--    (Goods-producing + Service-providing), which together are a clean,
--    non-overlapping split of all private employment. Summing every row in
--    industry_wages instead would wildly overcount, since the table
--    deliberately holds multiple NAICS aggregation levels at once (see the
--    README) -- e.g. "Construction" and "Manufacturing" are already
--    included inside "Goods-producing," so adding all three together
--    counts the same jobs 2-3 times over.
SELECT
    u.year,
    u.avg_unemployment_rate,
    q.total_q4_employment
FROM (
    SELECT strftime('%Y', date) AS year, ROUND(AVG(unemployment_rate), 2) AS avg_unemployment_rate
    FROM unemployment
    GROUP BY year
) u
JOIN (
    -- HAVING COUNT(*) = 2 requires BOTH domains (Goods-producing + Service-
    -- providing) to be non-suppressed before summing -- without it, a year
    -- where only one domain disclosed would silently report an
    -- artificially low total instead of being excluded as incomplete.
    SELECT CAST(year AS TEXT) AS year, SUM(avg_employment) AS total_q4_employment
    FROM industry_wages
    WHERE quarter = 4 AND industry_code IN ('101', '102') AND avg_employment IS NOT NULL
    GROUP BY year
    HAVING COUNT(*) = 2
) q ON u.year = q.year
ORDER BY u.year;


-- 5. How much of the industry-level data is BLS-suppressed vs disclosed,
--    by year -- useful context for anyone reading the industry_wages table.
SELECT
    year,
    COUNT(*) AS total_rows,
    SUM(CASE WHEN avg_employment IS NULL THEN 1 ELSE 0 END) AS suppressed_rows,
    ROUND(100.0 * SUM(CASE WHEN avg_employment IS NULL THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_suppressed
FROM industry_wages
GROUP BY year
ORDER BY year;
