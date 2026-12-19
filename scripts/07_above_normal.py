"""
Step 5b: Which health service areas (HSAs) are above their normal level
for this time of year, in the latest week?

"Normal" for an HSA = its own values in the same part of the year in the
4 previous seasons: the same week +/- 2 weeks, 4 years back -> up to 20 weeks.
"Above normal" = latest week > normal mean + 2 standard deviations.
(Same idea as CDC's "historical limits" comparison: judge a place against
its own past at the same time of year, so normal winter rises are not flagged.)

Input:  data/surveillance.duckdb, tables ed_raw and hsa_population
Output: results/above_normal_latest.csv
        results/fig2_flu_vs_normal.png
"""
import os

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DB = "data/surveillance.duckdb"
ILLNESSES = {"covid": "COVID-19", "flu": "Influenza", "rsv": "RSV"}
YEARS_BACK, WINDOW_DAYS, N_SD = 4, 14, 2
FLU, TEXT, MUTED, GRID, BAND = "#f47230", "#1f1f1f", "#6b6b6b", "#e6e6e6", "#d9d9d9"

os.makedirs("results", exist_ok=True)

# ---------------------------------------------------------------- 1. Load
# Counties in the same HSA repeat the same numbers, so keep one row per HSA-week.
con = duckdb.connect(DB, read_only=True)
df = con.sql("""
    SELECT hsa_nci_id,
           ANY_VALUE(hsa)                                      AS hsa,
           CAST(LEFT(week_end, 10) AS DATE)                    AS week_end,
           MAX(TRY_CAST(percent_visits_covid     AS DOUBLE))   AS covid,
           MAX(TRY_CAST(percent_visits_influenza AS DOUBLE))   AS flu,
           MAX(TRY_CAST(percent_visits_rsv       AS DOUBLE))   AS rsv
    FROM ed_raw
    WHERE county <> 'All'
    GROUP BY hsa_nci_id, week_end
""").df()
pop = con.sql("SELECT hsa_nci_id, pop2025, has_data FROM hsa_population").df()
con.close()

df["week_end"] = pd.to_datetime(df["week_end"])
df = df.merge(pop, on="hsa_nci_id", how="left")
df = df[df["has_data"] == True]                       # drop the 5 HSAs with no data
df["hsa"] = df["hsa"].str.replace(", TX", "", regex=False)   # shorter labels

latest = df["week_end"].max()
print(f"HSAs with data: {df['hsa_nci_id'].nunique()}  |  HSA-weeks: {len(df)}")
print(f"Latest week: {latest:%Y-%m-%d}")

# ---------------------------------------------------------------- 2. Baseline
# 364 days = exactly 52 weeks, so the shifted date is still a Saturday.
in_baseline = pd.Series(False, index=df.index)
windows = []
for k in range(1, YEARS_BACK + 1):
    target = latest - pd.Timedelta(days=364 * k)
    windows.append(f"{target - pd.Timedelta(days=WINDOW_DAYS):%Y-%m-%d} to "
                   f"{target + pd.Timedelta(days=WINDOW_DAYS):%Y-%m-%d}")
    in_baseline |= (df["week_end"] - target).abs() <= pd.Timedelta(days=WINDOW_DAYS)
base = df[in_baseline]
current = df[df["week_end"] == latest].set_index("hsa_nci_id")
print("Baseline windows:\n  " + "\n  ".join(windows))
print(f"Baseline weeks per HSA: {base.groupby('hsa_nci_id').size().min()}"
      f"-{base.groupby('hsa_nci_id').size().max()}")

# ---------------------------------------------------------------- 3. Compare
rows = []
for col, label in ILLNESSES.items():
    stats = base.groupby("hsa_nci_id")[col].agg(normal_mean="mean", normal_sd="std")
    t = current[["hsa", "pop2025", col]].join(stats).rename(columns={col: "current"})
    t["upper_limit"] = t["normal_mean"] + N_SD * t["normal_sd"]
    t["ratio_to_normal"] = t["current"] / t["normal_mean"].clip(lower=0.05)
    t["above_normal"] = t["current"] > t["upper_limit"]
    t.insert(0, "illness", label)
    rows.append(t.reset_index())
res = pd.concat(rows, ignore_index=True).round(
    {"current": 2, "normal_mean": 2, "normal_sd": 2, "upper_limit": 2, "ratio_to_normal": 2})
res["week_end"] = latest.strftime("%Y-%m-%d")
res.to_csv("results/above_normal_latest.csv", index=False)

total_pop = res.drop_duplicates("hsa_nci_id")["pop2025"].sum()
for label in ILLNESSES.values():
    r = res[res["illness"] == label].sort_values("ratio_to_normal", ascending=False)
    up = r[r["above_normal"]]
    print(f"\n{label}: {len(up)} of {len(r)} HSAs above normal "
          f"({up['pop2025'].sum():,} people, {100 * up['pop2025'].sum() / total_pop:.1f}% "
          f"of covered population)")
    print("  Top 8 by ratio to normal:")
    print(r.head(8)[["hsa", "pop2025", "current", "normal_mean", "upper_limit",
                     "ratio_to_normal", "above_normal"]].to_string(index=False))

# ---------------------------------------------------------------- 4. Figure 2 (flu)
f = res[res["illness"] == "Influenza"].sort_values("ratio_to_normal").reset_index(drop=True)
y = np.arange(len(f))
fig, ax = plt.subplots(figsize=(9, 0.21 * len(f) + 2.2), dpi=200)
low = (f["normal_mean"] - N_SD * f["normal_sd"]).clip(lower=0)
ax.hlines(y, low, f["upper_limit"], color=BAND, linewidth=5, zorder=1)
ax.scatter(f["normal_mean"], y, marker="|", s=60, color=MUTED, zorder=2)
above = f["above_normal"]
ax.scatter(f.loc[~above, "current"], y[~above], s=26, color="#4a4a4a", zorder=3,
           edgecolor="white", linewidth=0.8)
ax.scatter(f.loc[above, "current"], y[above], s=34, color=FLU, zorder=4,
           edgecolor="white", linewidth=0.8)

ax.set_yticks(y)
ax.set_yticklabels(f["hsa"], fontsize=7, color=TEXT)
ax.set_ylim(-0.8, len(f) - 0.2)
ax.set_xlim(left=0)
ax.set_xlabel("% of emergency department visits for influenza", fontsize=9, color=TEXT)
ax.xaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for side in ["top", "right", "left"]:
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#bdbdbd")
ax.tick_params(colors=MUTED, labelsize=8, length=0)

n_up = int(above.sum())
H = fig.get_figheight()
fig.suptitle(f"Flu vs. normal for this time of year, week ending {latest:%b %d, %Y}",
             x=0.02, y=1 - 0.2 / H, ha="left", va="top", fontsize=12, color=TEXT,
             fontweight="bold")
fig.text(0.02, 1 - 0.5 / H, va="top", s=
         f"{n_up} of {len(f)} Texas health service areas above normal. "
         f"Normal = same weeks (±2) in the previous {YEARS_BACK} seasons.",
         fontsize=8.5, color=MUTED, ha="left")
from matplotlib.lines import Line2D
handles = [Line2D([], [], color=BAND, linewidth=5, label="Normal range (mean ± 2 SD)"),
           Line2D([], [], color=MUTED, marker="|", linestyle="", markersize=8,
                  label="Normal mean"),
           Line2D([], [], color=FLU, marker="o", linestyle="", markersize=6,
                  label="This week: above normal"),
           Line2D([], [], color="#4a4a4a", marker="o", linestyle="", markersize=5,
                  label="This week: within normal")]
ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2,
          fontsize=7.5, frameon=False, labelcolor=TEXT, borderaxespad=0.3)
fig.text(0.02, 0.012, "Source: CDC NSSP (data.cdc.gov, rdmq-nq56). Sorted by this "
         "week's value divided by the normal mean.", fontsize=7, color=MUTED)
fig.subplots_adjust(left=0.30, right=0.97, top=1 - 1.35 / H, bottom=0.75 / H)
fig.savefig("results/fig2_flu_vs_normal.png", facecolor="white")
print("\nWrote results/above_normal_latest.csv and results/fig2_flu_vs_normal.png")
