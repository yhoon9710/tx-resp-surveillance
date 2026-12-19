"""
Step 3: Load the raw CDC download into a DuckDB database and run first quality checks.
Run from the project folder:   python scripts/01_load_and_qc.py
"""
import glob
import duckdb

# 1. Find the newest raw download (file names contain the date)
raw_file = sorted(glob.glob("data/raw/nssp_ed_texas_*.csv"))[-1]
print(f"Using raw file: {raw_file}")

# 2. Open the database (a single file; created if it doesn't exist)
con = duckdb.connect("data/surveillance.duckdb")

# 3. RAW table: exact copy of the CSV, every column kept as text
con.execute(f"""
    CREATE OR REPLACE TABLE ed_raw AS
    SELECT * FROM read_csv('{raw_file}', header = true, all_varchar = true)
""")

# 4. TYPED table: dates as dates, percentages as numbers, clearer names.
#    TRY_CAST gives NULL (empty) instead of crashing if a value isn't a number.
con.execute("""
    CREATE OR REPLACE TABLE ed_typed AS
    SELECT
        CAST(substr(week_end, 1, 10) AS DATE)         AS week_end,
        county,
        fips,
        hsa,
        hsa_nci_id,
        TRY_CAST(percent_visits_covid     AS DOUBLE)  AS pct_covid,
        TRY_CAST(percent_visits_influenza AS DOUBLE)  AS pct_flu,
        TRY_CAST(percent_visits_rsv       AS DOUBLE)  AS pct_rsv,
        TRY_CAST(percent_visits_combined  AS DOUBLE)  AS pct_combined,
        ed_trends_covid, ed_trends_influenza, ed_trends_rsv,
        ed_covid_level, ed_flu_level, ed_rsv_level,
        trend_source
    FROM ed_raw
""")


def show(title, sql):
    """Run a SQL query and print the result under a heading."""
    print(f"\n=== {title} ===")
    con.sql(sql).show(max_rows=30)


# A. The big picture
show("A. Overview", """
    SELECT count(*)                 AS rows,
           count(DISTINCT week_end) AS weeks,
           count(DISTINCT county)   AS locations,
           min(week_end)            AS first_week,
           max(week_end)            AS last_week
    FROM ed_typed
""")

# B. Statewide ('All') rows vs county rows
show("B. Statewide vs county rows", """
    SELECT CASE WHEN county = 'All' THEN 'Statewide' ELSE 'County' END AS row_type,
           count(*) AS rows
    FROM ed_typed
    GROUP BY row_type
""")

# C. Duplicates: the same county appearing twice in the same week
show("C. Duplicate county-weeks (should be empty)", """
    SELECT week_end, county, count(*) AS times_listed
    FROM ed_typed
    GROUP BY week_end, county
    HAVING count(*) > 1
    ORDER BY week_end, county
""")

# D. Missing weeks: gaps longer than 7 days between a county's rows
show("D. Gaps in the weekly series (should be empty)", """
    SELECT county, previous_week, week_end, days_between
    FROM (
        SELECT county,
               lag(week_end) OVER (PARTITION BY county ORDER BY week_end) AS previous_week,
               week_end,
               week_end - lag(week_end) OVER (PARTITION BY county ORDER BY week_end) AS days_between
        FROM (SELECT DISTINCT county, week_end FROM ed_typed)
    )
    WHERE days_between <> 7
    ORDER BY county, week_end
""")

# E. How many values are missing, per illness (county rows only)
show("E. Missing values (county rows)", """
    SELECT count(*)                                  AS county_rows,
           count(*) FILTER (WHERE pct_covid IS NULL) AS missing_covid,
           count(*) FILTER (WHERE pct_flu   IS NULL) AS missing_flu,
           count(*) FILTER (WHERE pct_rsv   IS NULL) AS missing_rsv
    FROM ed_typed
    WHERE county <> 'All'
""")

# F. Text that failed to become a number (blank cells are fine; real text is not)
show("F. Values that are not numbers (should be empty)", """
    SELECT percent_visits_influenza AS raw_value, count(*) AS rows
    FROM ed_raw
    WHERE percent_visits_influenza IS NOT NULL
      AND percent_visits_influenza <> ''
      AND TRY_CAST(percent_visits_influenza AS DOUBLE) IS NULL
    GROUP BY raw_value
""")

# G. Impossible values: a percentage must be between 0 and 100
show("G. Percentages outside 0-100 (should be empty)", """
    SELECT week_end, county, pct_covid, pct_flu, pct_rsv, pct_combined
    FROM ed_typed
    WHERE pct_covid < 0 OR pct_covid > 100
       OR pct_flu   < 0 OR pct_flu   > 100
       OR pct_rsv   < 0 OR pct_rsv   > 100
""")

# H. Counties that never have any numbers
show("H. Counties with no numbers in any week", """
    SELECT county, fips, any_value(hsa) AS hsa, count(*) AS weeks_listed
    FROM ed_typed
    WHERE county <> 'All'
    GROUP BY county, fips
    HAVING count(pct_flu) = 0
    ORDER BY county
""")

# I. Do all counties in the same health service area share one value each week?
show("I. HSA-weeks where counties disagree (expected empty)", """
    SELECT hsa, week_end, count(DISTINCT pct_flu) AS different_flu_values
    FROM ed_typed
    WHERE county <> 'All' AND pct_flu IS NOT NULL
    GROUP BY hsa, week_end
    HAVING count(DISTINCT pct_flu) > 1
    ORDER BY hsa, week_end
""")

# J. 'Combined' should equal COVID + flu + RSV (allowing for rounding)
show("J. Combined differs from the sum by more than 0.05 (count)", """
    SELECT count(*) AS rows_off,
           round(max(abs(pct_combined - (pct_covid + pct_flu + pct_rsv))), 3) AS biggest_difference
    FROM ed_typed
    WHERE abs(pct_combined - (pct_covid + pct_flu + pct_rsv)) > 0.05
""")

con.close()
print("\nDone. Database saved to data/surveillance.duckdb")
