"""
Step 5a: Statewide weekly trends and season comparison for Texas.

Input:  data/surveillance.duckdb, table ed_raw (statewide rows: county = 'All')
Output: results/fig1_statewide_trends.png
        results/season_peaks.csv
"""
import os

import duckdb
import matplotlib
matplotlib.use("Agg")                      # draw to a file, no window needed
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

DB = "data/surveillance.duckdb"
ILLNESSES = {"covid": "COVID-19", "flu": "Influenza", "rsv": "RSV"}
COLORS = {"covid": "#257de0", "flu": "#f47230", "rsv": "#00b894"}  # blue, orange, aqua
TEXT, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"

os.makedirs("results", exist_ok=True)

# ---------------------------------------------------------------- 1. Load
con = duckdb.connect(DB, read_only=True)
df = con.sql("""
    SELECT CAST(LEFT(week_end, 10) AS DATE)          AS week_end,
           CAST(percent_visits_covid     AS DOUBLE)  AS covid,
           CAST(percent_visits_influenza AS DOUBLE)  AS flu,
           CAST(percent_visits_rsv       AS DOUBLE)  AS rsv
    FROM ed_raw
    WHERE county = 'All'
    ORDER BY week_end
""").df()
con.close()
df["week_end"] = pd.to_datetime(df["week_end"])

print(f"Statewide weeks: {len(df)}  ({df['week_end'].min():%Y-%m-%d} to "
      f"{df['week_end'].max():%Y-%m-%d})")
print(f"Missing values: covid {df['covid'].isna().sum()}, "
      f"flu {df['flu'].isna().sum()}, rsv {df['rsv'].isna().sum()}")

# ---------------------------------------------------------------- 2. Seasons
# A respiratory "season" runs October through September, so winter stays in
# one season: Oct 2022 - Sep 2023 is season "2022-23".
start_year = df["week_end"].dt.year.where(df["week_end"].dt.month >= 10,
                                          df["week_end"].dt.year - 1)
df["season"] = start_year.astype(str) + "-" + (start_year + 1).astype(str).str[-2:]

rows = []
for season, g in df.groupby("season"):
    for col, label in ILLNESSES.items():
        peak = g.loc[g[col].idxmax()]
        rows.append({"season": season, "illness": label, "weeks_of_data": len(g),
                     "peak_percent": round(peak[col], 2),
                     "peak_week": peak["week_end"].strftime("%Y-%m-%d"),
                     "season_average": round(g[col].mean(), 2)})
peaks = pd.DataFrame(rows)
peaks.to_csv("results/season_peaks.csv", index=False)

print("\nPeak % of ED visits per season (week of the peak):")
for label in ILLNESSES.values():
    print(f"\n{label}")
    print(peaks[peaks["illness"] == label][
        ["season", "weeks_of_data", "peak_percent", "peak_week", "season_average"]
    ].to_string(index=False))
last = df["season"].iloc[-1]
print(f"\nNote: {last} is in progress ({(df['season'] == last).sum()} weeks so far), "
      f"so its 'peak' is only the highest week so far.")

# ---------------------------------------------------------------- 3. Figure 1
fig, ax = plt.subplots(figsize=(11, 5.2), dpi=200)
for col, label in ILLNESSES.items():
    ax.plot(df["week_end"], df[col], color=COLORS[col], linewidth=2, label=label)

# Season boundaries: a faint line every Oct 1 with the season name at the top
ymax = df[list(ILLNESSES)].max().max() * 1.12
for season in df["season"].unique():
    boundary = pd.Timestamp(f"{season[:4]}-10-01")
    ax.axvline(boundary, color=GRID, linewidth=1, zorder=0)
    ax.text(boundary + pd.Timedelta(days=10), ymax * 0.97, season,
            color=MUTED, fontsize=9, va="top")

ax.set_ylim(0, ymax)
ax.set_xlim(df["week_end"].min() - pd.Timedelta(days=7),
            df["week_end"].max() + pd.Timedelta(days=7))
ax.set_ylabel("% of emergency department visits", color=TEXT, fontsize=10)
ax.yaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
for side in ["top", "right", "left"]:
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#bdbdbd")
ax.tick_params(colors=MUTED, labelsize=9, length=0)

fig.suptitle("Texas: share of emergency department visits for COVID-19, flu and RSV",
             x=0.06, ha="left", fontsize=13, color=TEXT, fontweight="bold")
ax.set_title(f"Weekly, statewide, {df['week_end'].min():%b %Y} to "
             f"{df['week_end'].max():%b %Y}", loc="left", fontsize=10, color=MUTED)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.09), ncol=3, frameon=False,
          fontsize=10, labelcolor=TEXT, handlelength=1.6)
fig.text(0.06, 0.015, "Source: CDC National Syndromic Surveillance Program "
         "(data.cdc.gov, dataset rdmq-nq56)", fontsize=8, color=MUTED)
fig.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.2)
fig.savefig("results/fig1_statewide_trends.png", facecolor="white")
print("\nWrote results/fig1_statewide_trends.png and results/season_peaks.csv")
