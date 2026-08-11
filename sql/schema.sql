-- Schema for the Richmond, VA labor market SQLite database.
-- Applied fresh each time load_to_sqlite.py runs, so both tables are dropped
-- and recreated rather than assumed to already exist.

DROP TABLE IF EXISTS unemployment;
CREATE TABLE unemployment (
    date               TEXT NOT NULL,   -- ISO 8601 (YYYY-MM-DD), first of the month
    area               TEXT NOT NULL,
    unemployed         INTEGER,
    employed           INTEGER,
    labor_force        INTEGER,
    unemployment_rate  REAL,
    PRIMARY KEY (date, area)
);

DROP TABLE IF EXISTS industry_wages;
CREATE TABLE industry_wages (
    year            INTEGER NOT NULL,
    quarter         INTEGER NOT NULL,
    area            TEXT NOT NULL,
    industry_code   TEXT NOT NULL,
    industry_title  TEXT,
    avg_employment  REAL,   -- REAL, not INTEGER: NULL for BLS-suppressed industries
    avg_weekly_wage REAL,
    PRIMARY KEY (year, quarter, area, industry_code)
);
