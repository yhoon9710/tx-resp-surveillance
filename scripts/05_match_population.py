"""
Step 4: Match Texas county population (Census Vintage 2025) to the CDC NSSP data.

Inputs:  data/raw/co-est2025-alldata.csv   (Census county population, all states)
         data/surveillance.duckdb, table ed_raw   (CDC data, all columns as text)
Outputs: DuckDB tables pop_county, county_match, hsa_population
         results/county_match.csv, results/hsa_population.csv
"""
import os
import re

import duckdb
import pandas as pd

DB = "data/surveillance.duckdb"
CENSUS = "data/raw/co-est2025-alldata.csv"
YEARS = [2022, 2023, 2024, 2025]


def clean_name(name):
    """Make names comparable: lowercase, drop ' county', keep letters only.
    Example: 'DeWitt County' -> 'dewitt', 'De Witt' -> 'dewitt'."""
    if name is None or pd.isna(name):
        return None
    name = name.lower().replace(" county", "")
    return re.sub(r"[^a-z]", "", name)


def to_fips5(value):
    """CDC stores FIPS as a number (48001 or '48001.0'); Census splits it into
    state '48' + county '001'. Turn both into the same 5-character text."""
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    return f"{int(float(value)):05d}"


def section(title):
    print("\n" + "=" * 60 + "\n" + title + "\n" + "=" * 60)


# ---------------------------------------------------------------- 1. Census
section("1. Census population file")
census = pd.read_csv(CENSUS, dtype=str, encoding="latin-1")  # Census files are latin-1
tx = census[census["STATE"] == "48"]                          # 48 = Texas
state_row = tx[tx["SUMLEV"] == "040"]                         # 040 = whole state
pop = tx[tx["SUMLEV"] == "050"].copy()                        # 050 = county

pop["fips"] = pop["STATE"] + pop["COUNTY"]
pop["census_name"] = pop["CTYNAME"].str.replace(r" County$", "", regex=True)
for y in YEARS:
    pop[f"pop{y}"] = pop[f"POPESTIMATE{y}"].astype(int)
pop = pop[["fips", "census_name"] + [f"pop{y}" for y in YEARS]].reset_index(drop=True)

state_total = int(state_row["POPESTIMATE2025"].iloc[0])
county_sum = int(pop["pop2025"].sum())
print(f"Texas counties in Census file: {len(pop)} (expected 254)")
print(f"Duplicate FIPS: {pop['fips'].duplicated().sum()}")
print(f"Sum of county populations 2025: {county_sum:,}")
print(f"Texas state total 2025:         {state_total:,}  "
      f"-> {'MATCH' if county_sum == state_total else 'DIFFERENT'}")

# ---------------------------------------------------------------- 2. CDC
section("2. Counties in the CDC data")
con = duckdb.connect(DB)
nssp = con.sql("""
    SELECT DISTINCT county, fips, hsa, hsa_nci_id
    FROM ed_raw
    WHERE county <> 'All'
""").df()
nssp["fips"] = nssp["fips"].apply(to_fips5)
print(f"Distinct county rows in CDC data: {len(nssp)} (expected 254)")
print(f"Counties listed with more than one FIPS/HSA: "
      f"{nssp['county'].duplicated().sum()}")
print(f"Counties with no FIPS: {nssp['fips'].isna().sum()}")

# ---------------------------------------------------------------- 3. Match
section("3. Record matching (FIPS first, then check names)")
m = nssp.merge(pop, on="fips", how="outer", indicator=True)


def status(row):
    if row["_merge"] == "left_only":
        return "only_in_cdc"
    if row["_merge"] == "right_only":
        return "only_in_census"
    if row["county"] == row["census_name"]:
        return "match_exact"
    if clean_name(row["county"]) == clean_name(row["census_name"]):
        return "match_after_cleanup"
    return "name_conflict"


m["match_status"] = m.apply(status, axis=1)
m = m.drop(columns="_merge")
print(m["match_status"].value_counts().to_string())

problems = m[m["match_status"] != "match_exact"]
if len(problems):
    print("\nRows that need a look:")
    print(problems[["fips", "county", "census_name", "match_status"]].to_string(index=False))

# Second check: match by cleaned name only. Any county whose name matches but
# whose FIPS differs would mean one of the two sources has a wrong code.
by_name = nssp.assign(key=nssp["county"].apply(clean_name)).merge(
    pop.assign(key=pop["census_name"].apply(clean_name)),
    on="key", suffixes=("_cdc", "_census"))
fips_disagree = by_name[by_name["fips_cdc"] != by_name["fips_census"]]
print(f"\nSame name but different FIPS: {len(fips_disagree)}")
if len(fips_disagree):
    print(fips_disagree[["county", "fips_cdc", "fips_census"]].to_string(index=False))

# ---------------------------------------------------------------- 4. HSA population
section("4. Population per Health Service Area (HSA)")
reporting = con.sql("""
    SELECT hsa_nci_id,
           COUNT(NULLIF(TRIM(percent_visits_covid), '')) AS n_covid_values
    FROM ed_raw
    WHERE county <> 'All'
    GROUP BY hsa_nci_id
""").df()
matched = m[m["match_status"].str.startswith("match")]
hsa = (matched.groupby(["hsa_nci_id", "hsa"], as_index=False)
       .agg(n_counties=("fips", "count"),
            **{f"pop{y}": (f"pop{y}", "sum") for y in YEARS}))
hsa = hsa.merge(reporting, on="hsa_nci_id", how="left")
hsa["has_data"] = hsa["n_covid_values"] > 0
hsa = hsa.drop(columns="n_covid_values").sort_values("pop2025", ascending=False)

with_data = hsa[hsa["has_data"]]
print(f"HSAs total: {len(hsa)}  |  with data: {len(with_data)}  |  "
      f"never report: {(~hsa['has_data']).sum()}")
print(f"Texas population covered by HSAs with data: "
      f"{with_data['pop2025'].sum():,} of {state_total:,} "
      f"({100 * with_data['pop2025'].sum() / state_total:.1f}%)")
print("\nHSAs with no data:")
print(hsa[~hsa["has_data"]][["hsa", "n_counties", "pop2025"]].to_string(index=False))
cols = ["hsa", "n_counties", "pop2025"]
print("\n5 largest HSAs with data:")
print(with_data.head(5)[cols].to_string(index=False))
print("\n5 smallest HSAs with data (expect the noisiest numbers here):")
print(with_data.tail(5)[cols].to_string(index=False))

# ---------------------------------------------------------------- 5. Save
section("5. Saving")
for name, df in [("pop_county", pop), ("county_match", m), ("hsa_population", hsa)]:
    con.register("tmp", df)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM tmp")
    con.unregister("tmp")
    print(f"DuckDB table {name}: {len(df)} rows")
con.close()

os.makedirs("results", exist_ok=True)
m.to_csv("results/county_match.csv", index=False)
hsa.to_csv("results/hsa_population.csv", index=False)
print("Wrote results/county_match.csv and results/hsa_population.csv")
