"""
Step 3 follow-up 2: which weeks have a Combined value, and how many rows are
logically impossible (Combined smaller than one of its own parts)?
Run from the project folder:   python scripts/03_combined_coverage.py
"""
import duckdb

con = duckdb.connect("data/surveillance.duckdb", read_only=True)


def show(title, sql):
    print(f"\n=== {title} ===")
    con.sql(sql).show(max_rows=30)


show("1. Weeks with vs without a Combined value (statewide row)", """
    SELECT CASE WHEN pct_combined IS NULL THEN 'Combined missing'
                ELSE 'Combined present' END AS status,
           count(*)      AS weeks,
           min(week_end) AS first_week,
           max(week_end) AS last_week
    FROM ed_typed
    WHERE county = 'All'
    GROUP BY status
""")

show("2. Impossible rows: Combined smaller than the biggest single illness", """
    SELECT count(*) AS impossible_area_weeks,
           count(DISTINCT hsa) AS areas_involved
    FROM (SELECT DISTINCT hsa, week_end, pct_covid, pct_flu, pct_rsv, pct_combined
          FROM ed_typed WHERE county <> 'All')
    WHERE pct_combined < greatest(pct_covid, pct_flu, pct_rsv) - 0.05
""")

show("3. Areas with impossible rows", """
    SELECT hsa, count(*) AS impossible_weeks
    FROM (SELECT DISTINCT hsa, week_end, pct_covid, pct_flu, pct_rsv, pct_combined
          FROM ed_typed WHERE county <> 'All')
    WHERE pct_combined < greatest(pct_covid, pct_flu, pct_rsv) - 0.05
    GROUP BY hsa
    ORDER BY impossible_weeks DESC
""")

con.close()
