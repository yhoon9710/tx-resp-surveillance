"""
Step 6b: Tune EARS C2 alerts so a person could act on them.

Two rules on top of the raw C2 alerts (table ears_c2 from scripts/08):
  1. Minimum rise: ignore an alert unless this week is at least MIN_RISE
     percentage points above the baseline mean (1.0 for COVID-19 and flu,
     0.5 for RSV, whose values are about 5x smaller). Removes "0.2% -> 1%" alerts.
  2. Onset only: in a run of alert weeks, count only the first week.
     Later weeks of the same run = "ongoing signal", not a new alert.

Then check that tuning kept the early warning, and list the signals active now.

Input:  data/surveillance.duckdb, table ears_c2
Output: DuckDB table alerts_tuned; results/active_signals.csv;
        results/alert_tuning_summary.csv; results/fig4_alert_tuning.png
"""
import os

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DB = "data/surveillance.duckdb"
MIN_RISE = {"COVID-19": 1.0, "Influenza": 1.0, "RSV": 0.5}
LEAD_WINDOW = 8
FLU, RAW, TEXT, MUTED, GRID = "#f47230", "#9a9a9a", "#1f1f1f", "#6b6b6b", "#e6e6e6"
os.makedirs("results", exist_ok=True)

# ---------------------------------------------------------------- 1. Load + rules
con = duckdb.connect(DB)
d = con.sql("SELECT * FROM ears_c2 ORDER BY area_id, illness, week_end").df()
d["week_end"] = pd.to_datetime(d["week_end"])
d["alert"] = d["alert"].fillna(False).astype(bool)
d["rise"] = d["value"] - d["base_mean"]
d["alert_big"] = d["alert"] & (d["rise"] >= d["illness"].map(MIN_RISE))
prev = d.groupby(["area_id", "illness"])["alert_big"].shift(1, fill_value=False).astype(bool)
d["onset"] = d["alert_big"] & ~prev
d["run_id"] = d.groupby(["area_id", "illness"])["onset"].cumsum()

H = d[d["area_id"] != "TX"]
S = d[d["area_id"] == "TX"]

# ---------------------------------------------------------------- 2. Before vs after
print("=== Alert counts, 56 HSAs, Oct 2022 - Dec 2026 ===")
summ = H.groupby("illness").agg(raw_alerts=("alert", "sum"),
                                after_min_rise=("alert_big", "sum"),
                                onsets=("onset", "sum"))
summ.loc["Total"] = summ.sum()
summ["kept_%"] = (100 * summ["onsets"] / summ["raw_alerts"]).round(1)
print(summ.to_string())
summ.to_csv("results/alert_tuning_summary.csv")

weeks = H["week_end"].nunique()
print(f"\nPer week across Texas: {summ.loc['Total', 'raw_alerts'] / weeks:.1f} raw alerts "
      f"-> {summ.loc['Total', 'onsets'] / weeks:.1f} new signals")

print("\nNew signals (onsets) per season:")
print(H[H["onset"]].groupby(["season", "illness"]).size().unstack(fill_value=0).to_string())

# ---------------------------------------------------------------- 3. Early warning kept?
print(f"\n=== Early warning with tuned alerts (HSA onsets in the {LEAD_WINDOW} weeks "
      f"before the first statewide tuned alert) ===")
rows = []
for (ill, season), s in S[S["alert_big"]].groupby(["illness", "season"]):
    first_state = s["week_end"].min()
    firsts = H[(H["illness"] == ill) & (H["season"] == season) & H["onset"]] \
        .groupby("area_id")["week_end"].min()
    earlier = firsts[(firsts < first_state) &
                     (firsts >= first_state - pd.Timedelta(weeks=LEAD_WINDOW))]
    lead = (first_state - earlier).dt.days / 7
    rows.append({"illness": ill, "season": season,
                 "first_statewide_alert": first_state.strftime("%Y-%m-%d"),
                 "hsas_earlier": len(earlier),
                 "median_lead_weeks": lead.median() if len(lead) else np.nan,
                 "max_lead_weeks": lead.max() if len(lead) else np.nan})
print(pd.DataFrame(rows).to_string(index=False) if rows else
      "The statewide series never passes the tuned rules")

# ---------------------------------------------------------------- 4. Active now
latest = d["week_end"].max()
runs = d[d["alert_big"]].groupby(["area_id", "illness", "run_id"]).agg(
    onset_week=("week_end", "min"), last_week=("week_end", "max"),
    weeks_running=("week_end", "count")).reset_index()
now = d[(d["week_end"] == latest) & d["alert_big"]].merge(
    runs, on=["area_id", "illness", "run_id"])
now = now.sort_values(["illness", "c2"], ascending=[True, False])
now["onset_week"] = now["onset_week"].dt.strftime("%Y-%m-%d")
cols = ["illness", "area", "pop2025", "onset_week", "weeks_running",
        "value", "base_mean", "rise", "c2"]
now = now[cols].round({"value": 2, "base_mean": 2, "rise": 2, "c2": 1})
now.to_csv("results/active_signals.csv", index=False)
print(f"\n=== Signals active in the week ending {latest:%Y-%m-%d} ===")
print(now.to_string(index=False) if len(now) else "None")

new4 = H[H["onset"] & (H["week_end"] > latest - pd.Timedelta(days=28))]
print(f"\nNew signals in the last 4 weeks: {len(new4)}")
if len(new4):
    t = new4.sort_values(["week_end", "illness"]).copy()
    t["week_end"] = t["week_end"].dt.strftime("%Y-%m-%d")
    print(t[["week_end", "illness", "area", "value", "base_mean", "c2"]]
          .round({"value": 2, "base_mean": 2, "c2": 1}).to_string(index=False))

# ---------------------------------------------------------------- 5. Save
keep = ["area_id", "area", "pop2025", "illness", "season", "week_end", "value",
        "base_mean", "c2", "rise", "alert", "alert_big", "onset", "run_id"]
con.register("tmp", d[keep])
con.execute("CREATE OR REPLACE TABLE alerts_tuned AS SELECT * FROM tmp")
con.close()
print("\nSaved DuckDB table alerts_tuned, results/active_signals.csv, "
      "results/alert_tuning_summary.csv")

# ---------------------------------------------------------------- 6. Figure 4
f = H[H["illness"] == "Influenza"].groupby("week_end").agg(
    raw=("alert", "sum"), onsets=("onset", "sum")).reset_index()
fig, ax = plt.subplots(figsize=(11, 4.6), dpi=200)
ax.plot(f["week_end"], f["raw"], color=RAW, linewidth=2,
        label=f"Raw EARS C2 alerts ({int(f['raw'].sum()):,} in total)")
ax.plot(f["week_end"], f["onsets"], color=FLU, linewidth=2,
        label=f"After tuning: new signals only ({int(f['onsets'].sum()):,} in total)")
ax.set_ylim(0, 58)
ax.set_ylabel("Number of health service areas (of 56)", fontsize=10, color=TEXT)
ax.yaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for side in ["top", "right", "left"]:
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#bdbdbd")
ax.tick_params(colors=MUTED, labelsize=9, length=0)
ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
fig.suptitle("Flu alerts per week in Texas: before and after tuning", x=0.06,
             ha="left", fontsize=13, color=TEXT, fontweight="bold")
ax.set_title("Tuning keeps only the first week of each alert run, and only rises of "
             "at least 1 percentage point", loc="left", fontsize=9.5, color=MUTED)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.08), ncol=2, frameon=False,
          fontsize=9, labelcolor=TEXT)
fig.text(0.06, 0.015, "Source: CDC NSSP (data.cdc.gov, rdmq-nq56). "
         "Weekly adaptation of EARS C2.", fontsize=7.5, color=MUTED)
fig.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.2)
fig.savefig("results/fig4_alert_tuning.png", facecolor="white")
print("Wrote results/fig4_alert_tuning.png")
