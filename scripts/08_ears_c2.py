"""
Step 6: EARS C2 aberration detection (the method used in CDC's ESSENCE),
adapted to weekly data.

For every area and week:
  baseline = the 7 weeks before, skipping the 2 most recent weeks (guard band),
             i.e. weeks t-3 ... t-9
  C2       = (this week - baseline mean) / baseline SD
  alert    = C2 > 3
The guard band stops the start of a rise from hiding inside its own baseline.
SD floor 0.2 points: when the baseline is flat (e.g. RSV in summer), a tiny
SD would turn any small wobble into an alert.

Input:  data/surveillance.duckdb (ed_raw, hsa_population, pop_county)
Output: DuckDB table ears_c2; results/ears_c2_alerts.csv;
        results/fig3_ears_c2_example.png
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
ILLNESSES = {"covid": "COVID-19", "flu": "Influenza", "rsv": "RSV"}
BASE_WEEKS, GUARD, THRESHOLD, SD_FLOOR = 7, 2, 3.0, 0.2
FOCUS_ILLNESS = "Influenza"
FOCUS_HSA = "Tom Green (San Angelo) - Runnels"
FLU, TEXT, MUTED, GRID = "#f47230", "#1f1f1f", "#6b6b6b", "#e6e6e6"
os.makedirs("results", exist_ok=True)

# ---------------------------------------------------------------- 1. Load
con = duckdb.connect(DB)
cols = """CAST(LEFT(week_end, 10) AS DATE)                  AS week_end,
          MAX(TRY_CAST(percent_visits_covid     AS DOUBLE)) AS covid,
          MAX(TRY_CAST(percent_visits_influenza AS DOUBLE)) AS flu,
          MAX(TRY_CAST(percent_visits_rsv       AS DOUBLE)) AS rsv"""
hsa = con.sql(f"""SELECT hsa_nci_id AS area_id, ANY_VALUE(hsa) AS area, {cols}
                  FROM ed_raw WHERE county <> 'All' GROUP BY hsa_nci_id, 3""").df()
state = con.sql(f"""SELECT 'TX' AS area_id, 'Texas (statewide)' AS area, {cols}
                    FROM ed_raw WHERE county = 'All' GROUP BY 3""").df()
pop = con.sql("SELECT hsa_nci_id AS area_id, pop2025, has_data FROM hsa_population").df()
state_pop = con.execute("SELECT SUM(pop2025) FROM pop_county").fetchall()[0][0]

hsa = hsa.merge(pop, on="area_id", how="left")
hsa = hsa[hsa["has_data"] == True].drop(columns="has_data")
state["pop2025"] = state_pop
wide = pd.concat([hsa, state], ignore_index=True)
wide["area"] = wide["area"].str.replace(", TX", "", regex=False)
wide["week_end"] = pd.to_datetime(wide["week_end"])

long = wide.melt(id_vars=["area_id", "area", "pop2025", "week_end"],
                 value_vars=list(ILLNESSES), var_name="illness", value_name="value")
long["illness"] = long["illness"].map(ILLNESSES)
long = long.sort_values(["area_id", "illness", "week_end"]).reset_index(drop=True)
start_year = long["week_end"].dt.year.where(long["week_end"].dt.month >= 10,
                                            long["week_end"].dt.year - 1)
long["season"] = start_year.astype(str) + "-" + (start_year + 1).astype(str).str[-2:]
print(f"Areas: {long['area_id'].nunique()} (56 HSAs + statewide)  |  rows: {len(long):,}")

# ---------------------------------------------------------------- 2. EARS C2
g = long.groupby(["area_id", "illness"])["value"]
lagged = lambda s: s.shift(GUARD + 1).rolling(BASE_WEEKS)
long["base_mean"] = g.transform(lambda s: lagged(s).mean())
long["base_sd"] = g.transform(lambda s: lagged(s).std())
long["sd_used"] = long["base_sd"].clip(lower=SD_FLOOR)
long["c2"] = (long["value"] - long["base_mean"]) / long["sd_used"]
long["threshold"] = long["base_mean"] + THRESHOLD * long["sd_used"]
long["alert"] = long["c2"] > THRESHOLD
scored = long.dropna(subset=["c2"])
print(f"Weeks with a full baseline: {len(scored):,} "
      f"(the first {BASE_WEEKS + GUARD} weeks of each area cannot be scored)")

H = scored[scored["area_id"] != "TX"]
S = scored[scored["area_id"] == "TX"]

# ---------------------------------------------------------------- 3. Summaries
print("\n=== Alerts per season (HSA level) ===")
summ = (H.groupby(["illness", "season"])
        .agg(alert_weeks=("alert", "sum"),
             hsas_with_alert=("area_id", lambda a: a[H.loc[a.index, "alert"]].nunique()))
        .reset_index())
summ["statewide_alert_weeks"] = summ.apply(
    lambda r: int(S[(S["illness"] == r["illness"]) & (S["season"] == r["season"])]["alert"].sum()),
    axis=1)
print(summ.to_string(index=False))

latest = scored["week_end"].max()
recent = scored[(scored["week_end"] > latest - pd.Timedelta(days=28)) & scored["alert"]]
print(f"\n=== Alerts in the last 4 weeks (to {latest:%Y-%m-%d}) ===")
if len(recent):
    counts = recent.groupby(["illness", "week_end"]).size().unstack(fill_value=0)
    counts.columns = [c.strftime("%m-%d") for c in counts.columns]
    print("Number of areas alerting per week:")
    print(counts.to_string())
    top = recent.sort_values("c2", ascending=False).head(15).copy()
    top["week_end"] = top["week_end"].dt.strftime("%Y-%m-%d")
    print("\nStrongest 15 alerts (highest C2):")
    print(top[["illness", "week_end", "area", "pop2025", "value", "base_mean", "c2"]]
          .round({"value": 2, "base_mean": 2, "c2": 1}).to_string(index=False))
else:
    print("None")

LEAD_WINDOW = 8   # only count HSA alerts in the 8 weeks before the statewide alert
print(f"\n=== Early warning: HSAs alerting in the {LEAD_WINDOW} weeks before the statewide series ===")
rows = []
for (ill, season), s in S[S["alert"]].groupby(["illness", "season"]):
    first_state = s["week_end"].min()
    firsts = H[(H["illness"] == ill) & (H["season"] == season) & H["alert"]] \
        .groupby("area_id")["week_end"].min()
    earlier = firsts[(firsts < first_state) &
                     (firsts >= first_state - pd.Timedelta(weeks=LEAD_WINDOW))]
    lead = ((first_state - earlier).dt.days / 7)
    rows.append({"illness": ill, "season": season,
                 "first_statewide_alert": first_state.strftime("%Y-%m-%d"),
                 "hsas_alerting_earlier": len(earlier),
                 "median_lead_weeks": lead.median() if len(lead) else np.nan,
                 "max_lead_weeks": lead.max() if len(lead) else np.nan})
print(pd.DataFrame(rows).to_string(index=False) if rows else "No statewide alerts")

print("\n=== Noise check: alert rate by HSA size ===")
sizes = H.drop_duplicates("area_id")[["area_id", "pop2025"]].copy()
sizes["size_group"] = pd.qcut(sizes["pop2025"], 3, labels=["small", "medium", "large"])
rate = H.merge(sizes[["area_id", "size_group"]], on="area_id") \
    .groupby(["size_group", "illness"], observed=True)["alert"].mean().mul(100).round(1) \
    .unstack()
print("% of scored weeks with an alert:")
print(rate.to_string())

# ---------------------------------------------------------------- 4. Save
keep = ["area_id", "area", "pop2025", "illness", "season", "week_end", "value",
        "base_mean", "base_sd", "sd_used", "threshold", "c2", "alert"]
out = long[keep]
con.register("tmp", out)
con.execute("CREATE OR REPLACE TABLE ears_c2 AS SELECT * FROM tmp")
con.close()
scored[scored["alert"]][keep].round({c: 3 for c in ["value", "base_mean", "base_sd", "sd_used", "threshold", "c2"]}).to_csv("results/ears_c2_alerts.csv", index=False)
print(f"\nSaved DuckDB table ears_c2 ({len(out):,} rows) and "
      f"results/ears_c2_alerts.csv ({int(scored['alert'].sum())} alerts)")

# ---------------------------------------------------------------- 5. Figure 3
cur_season = scored["season"].max()
if FOCUS_HSA is None:
    pick = H[(H["illness"] == FOCUS_ILLNESS) & (H["season"] == cur_season)] \
        .groupby(["area_id", "area", "pop2025"])["alert"].sum().reset_index() \
        .sort_values(["alert", "pop2025"], ascending=False)
    focus_id, focus_name = pick.iloc[0]["area_id"], pick.iloc[0]["area"]
else:
    focus_name = FOCUS_HSA
    focus_id = H[H["area"] == FOCUS_HSA]["area_id"].iloc[0]

d = long[(long["area_id"] == focus_id) & (long["illness"] == FOCUS_ILLNESS)
         & (long["week_end"] >= pd.Timestamp("2024-10-01"))]
fig, ax = plt.subplots(figsize=(11, 4.8), dpi=200)
ax.step(d["week_end"], d["threshold"], where="mid", color="#9a9a9a", linewidth=1.2,
        linestyle="--", label="Alert threshold (baseline mean + 3 SD)")
ax.plot(d["week_end"], d["value"], color=FLU, linewidth=2, label="Flu, % of ED visits")
a = d[d["alert"]]
ax.scatter(a["week_end"], a["value"], s=55, color=FLU, edgecolor=TEXT, linewidth=1.3,
           zorder=5, label=f"EARS C2 alert ({len(a)} weeks)")
ax.set_ylim(0, max(d["value"].max(), d["threshold"].max()) * 1.1)
ax.set_ylabel("% of emergency department visits", fontsize=10, color=TEXT)
ax.yaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for side in ["top", "right", "left"]:
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#bdbdbd")
ax.tick_params(colors=MUTED, labelsize=9, length=0)
ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
fig.suptitle(f"EARS C2 alerts for flu: {focus_name}", x=0.06, ha="left",
             fontsize=13, color=TEXT, fontweight="bold")
ax.set_title("An alert means this week is more than 3 SD above the 7 weeks before it "
             "(skipping the 2 most recent)", loc="left", fontsize=9.5, color=MUTED)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.08), ncol=3, frameon=False,
          fontsize=9, labelcolor=TEXT)
fig.text(0.06, 0.015, "Source: CDC NSSP (data.cdc.gov, rdmq-nq56). "
         "Weekly adaptation of EARS C2; SD floor 0.2 points.", fontsize=7.5, color=MUTED)
fig.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.2)
fig.savefig("results/fig3_ears_c2_example.png", facecolor="white")
print(f"Wrote results/fig3_ears_c2_example.png (area: {focus_name})")
