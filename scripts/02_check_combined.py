"""
Step 3 follow-up: why does 'Combined' often not equal COVID + flu + RSV?
Run from the project folder:   python scripts/02_check_combined.py
"""
import duckdb

con = duckdb.connect("data/surveillance.duckdb", read_only=True)


def show(title, sql):
    print(f"\n=== {title} ===")
    con.sql(sql).show(max_rows=30)


# Counties in the same HSA share identical numbers, so shrink the data to
# one row per HSA per week (plus statewide rows) before counting problems.
con.execute("""
    CREATE TEMP TABLE hsa_week AS
    SELECT DISTINCT
        CASE WHEN county = 'All' THEN 'STATEWIDE' ELSE hsa END AS area,
        week_end, pct_covid, pct_flu, pct_rsv, pct_combined,
        round(pct_combined - (pct_covid + pct_flu + pct_rsv), 2) AS diff
    FROM ed_typed
    WHERE pct_combined IS NOT NULL
""")

show("1. Area-weeks where Combined is off by more than 0.05", """
    SELECT count(*)                                  AS area_weeks,
           count(*) FILTER (WHERE abs(diff) > 0.05)  AS off,
           round(100.0 * count(*) FILTER (WHERE abs(diff) > 0.05) / count(*), 1) AS pct_off
    FROM hsa_week
""")

show("2. Direction of the difference", """
    SELECT CASE WHEN diff >  0.05 THEN 'Combined BIGGER than sum'
                WHEN diff < -0.05 THEN 'Combined SMALLER than sum'
                ELSE 'Matches (within 0.05)' END AS direction,
           count(*) AS area_weeks
    FROM hsa_week
    GROUP BY direction
""")

show("3. Size of the differences (off rows only)", """
    SELECT CASE WHEN abs(diff) <= 0.2 THEN 'a) 0.05-0.2'
                WHEN abs(diff) <= 1   THEN 'b) 0.2-1'
                WHEN abs(diff) <= 5   THEN 'c) 1-5'
                ELSE                       'd) over 5' END AS size,
           count(*) AS area_weeks
    FROM hsa_week
    WHERE abs(diff) > 0.05
    GROUP BY size
    ORDER BY size
""")

show("4. Statewide rows that are off", """
    SELECT count(*) AS statewide_weeks,
           count(*) FILTER (WHERE abs(diff) > 0.05) AS off
    FROM hsa_week
    WHERE area = 'STATEWIDE'
""")

show("5. Areas with the most mismatched weeks (top 15)", """
    SELECT area,
           count(*) FILTER (WHERE abs(diff) > 0.05) AS off_weeks,
           count(*)                                AS total_weeks,
           round(avg(pct_combined), 2)             AS avg_combined
    FROM hsa_week
    GROUP BY area
    ORDER BY off_weeks DESC
    LIMIT 15
""")

show("6. Biggest mismatches", """
    SELECT area, week_end, pct_covid, pct_flu, pct_rsv, pct_combined, diff
    FROM hsa_week
    ORDER BY abs(diff) DESC
    LIMIT 15
""")

con.close()
