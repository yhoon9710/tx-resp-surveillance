"""
Step 7a: Export clean CSV files for the Tableau dashboard.

Tableau Public can't read DuckDB, so this writes three plain CSV files:
  tableau/data/weekly.csv         one row per area x illness x week
                                  (value, threshold, C2, signal status) -> trend chart
  tableau/data/county_status.csv  one row per county x illness for the latest week
                                  (status, FIPS, state) -> county map
  tableau/data/active_signals.csv areas with an active signal in the latest week -> table

The field "area" (health service area name) is spelled the same in all three,
so a click on the map can filter the chart and the table.

Input:  data/surveillance.duckdb (alerts_tuned, ears_c2, county_match, hsa_population)
"""
import os

import duckdb
import numpy as np
import pandas as pd

DB = "data/surveillance.duckdb"
OUT = "tableau/data"
ILLNESSES = ["COVID-19", "Influenza", "RSV"]
os.makedirs(OUT, exist_ok=True)

con = duckdb.connect(DB, read_only=True)

# ---------------------------------------------------------------- 1. Weekly table
w = con.sql("""
    SELECT a.area_id, a.area, a.pop2025, a.illness, a.season,
           CAST(a.week_end AS DATE) AS week_end,
           a.value, a.base_mean, e.threshold, a.c2, a.rise,
           a.alert AS raw_alert, a.alert_big AS signal, a.onset AS new_signal, a.run_id
    FROM alerts_tuned a
    JOIN ears_c2 e USING (area_id, illness, week_end)
    ORDER BY a.area_id, a.illness, a.week_end
""").df()
w["week_end"] = pd.to_datetime(w["week_end"])
for c in ["raw_alert", "signal", "new_signal"]:
    w[c] = w[c].fillna(False).astype(bool)
w["status"] = np.select([w["c2"].isna(), w["new_signal"], w["signal"]],
                        ["Not scored", "New signal", "Ongoing signal"], "No signal")
w["level"] = np.where(w["area_id"] == "TX", "Statewide", "Health service area")

latest = w["week_end"].max()
print(f"Weekly rows: {len(w):,}  |  areas: {w['area_id'].nunique()}  |  "
      f"weeks: {w['week_end'].nunique()}  |  latest week: {latest:%Y-%m-%d}")

# ---------------------------------------------------------------- 2. Latest status per HSA
runs = w[w["signal"]].groupby(["area_id", "illness", "run_id"]).agg(
    onset_week=("week_end", "min"), weeks_running=("week_end", "count")).reset_index()
now = w[w["week_end"] == latest].merge(runs, on=["area_id", "illness", "run_id"], how="left")
now.loc[~now["signal"], ["onset_week", "weeks_running"]] = np.nan
now["onset_week"] = pd.to_datetime(now["onset_week"]).dt.strftime("%Y-%m-%d")
now["weeks_running"] = now["weeks_running"].astype("Int64")   # whole numbers, not 1.0

hsa_now = now[now["area_id"] != "TX"]
print("\nHSAs by status in the latest week (should match results/active_signals.csv):")
print(hsa_now.groupby(["illness", "status"]).size().unstack(fill_value=0).to_string())

# ---------------------------------------------------------------- 3. County map table
counties = con.sql("""
    SELECT m.fips, m.census_name AS county, m.hsa_nci_id AS area_id,
           m.pop2025 AS county_pop, h.has_data,
           REPLACE(h.hsa, ', TX', '') AS area
    FROM county_match m
    JOIN hsa_population h ON m.hsa_nci_id = h.hsa_nci_id
""").df()
con.close()
counties["state"] = "Texas"

status_cols = ["area_id", "illness", "status", "value", "base_mean", "c2",
               "onset_week", "weeks_running"]
cs = counties.merge(pd.DataFrame({"illness": ILLNESSES}), how="cross") \
    .merge(hsa_now[status_cols], on=["area_id", "illness"], how="left")
cs.loc[cs["has_data"] != True, "status"] = "No data"
cs["week_end"] = latest.strftime("%Y-%m-%d")
cs = cs[["fips", "county", "state", "county_pop", "area", "area_id", "illness",
         "week_end", "status", "value", "base_mean", "c2", "onset_week", "weeks_running"]]
print(f"\nCounty map rows: {len(cs)} (254 counties x 3 illnesses = 762)")
print(cs.groupby(["illness", "status"]).size().unstack(fill_value=0).to_string())

# ---------------------------------------------------------------- 4. Active signals table
act = hsa_now[hsa_now["signal"]].sort_values(["illness", "c2"], ascending=[True, False])
act = act[["illness", "area", "pop2025", "status", "onset_week", "weeks_running",
           "value", "base_mean", "rise", "c2"]].copy()
act["week_end"] = latest.strftime("%Y-%m-%d")

# ---------------------------------------------------------------- 5. Write
w["week_end"] = w["week_end"].dt.strftime("%Y-%m-%d")
w = w.drop(columns="run_id")
num = {"value": 3, "base_mean": 3, "threshold": 3, "c2": 2, "rise": 3}
w.round(num).to_csv(f"{OUT}/weekly.csv", index=False)
cs.round({"value": 3, "base_mean": 3, "c2": 2}).to_csv(f"{OUT}/county_status.csv", index=False)
act.round({"value": 3, "base_mean": 3, "rise": 3, "c2": 2}) \
    .to_csv(f"{OUT}/active_signals.csv", index=False)
print(f"\nWrote {OUT}/weekly.csv ({len(w):,} rows), {OUT}/county_status.csv "
      f"({len(cs)} rows), {OUT}/active_signals.csv ({len(act)} rows)")
