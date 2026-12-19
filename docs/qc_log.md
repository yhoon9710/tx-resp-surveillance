# Data quality log

**Dataset:** CDC National Syndromic Surveillance Program (NSSP), *Emergency Department Visit Trajectories by State and Sub-State Regions* (data.cdc.gov ID `rdmq-nq56`), filtered to Texas.
**Downloaded:** 2026-12-18 (`data/raw/nssp_ed_texas_2026-12-18.csv`). CDC updates this dataset weekly and may revise past weeks, so results reflect this download.
**Scripts:** `scripts/01_load_and_qc.py`, `scripts/02_check_combined.py`, `scripts/03_combined_coverage.py`

## Summary
| Item | Value |
|---|---|
| Rows | 56,100 (254 counties + 1 statewide row, × 220 weeks) |
| Weeks | 2022-10-01 to 2026-12-12 (weekly, no gaps) |
| Counties with data | 245 of 254 |
| Health Service Areas (HSAs) with data | 56 (5 HSAs never report) |

## Checks
| # | Check | Result | Action |
|---|---|---|---|
| A | Overall size and date range | 56,100 rows, 220 weeks, 255 locations | None |
| B | Statewide vs county rows | 220 statewide, 55,880 county | Keep statewide rows separate from counties |
| C | Duplicate county-weeks | 0 | None |
| D | Missing weeks | 0 gaps | None |
| E | Missing COVID / flu / RSV values | 1,980 each (= 9 counties × 220 weeks) | See H |
| F | Text in number columns | 0 | None |
| G | Percentages outside 0–100 | 0 | None |
| H | Counties with no data in any week | 9: Brown, Coleman, Mills, San Saba, Collingsworth, Lipscomb, Scurry, Terry, Yoakum (5 HSAs) | Excluded from analysis; shown as "no data" on maps |
| I | Counties in the same HSA with different values | 0 | Analysis unit = HSA (56), not county |
| J | Combined = COVID + flu + RSV? | Often not (details below) | Combined column not used |

## Issue 1: Values are reported per HSA, not per county
CDC reports each county using its Health Service Area (a group of counties that share hospitals). Every county in an HSA has identical values every week (check I). Treating 245 counties as independent would overcount the evidence, so trends and anomaly detection are run on the 56 HSAs, and county maps show each county's HSA value.

## Issue 2: The "Combined" column is unreliable
CDC documents Combined as the sum of COVID-19, influenza and RSV visits. Testing this (one row per HSA per week, to avoid counting repeats):
- **Discontinued:** present only 2022-10-01 to 2024-09-28 (105 of 220 weeks); blank afterward.
- **Often differs from the sum:** 2,160 of 5,985 area-weeks (36.1%) differ by more than 0.05 points. Combined is usually smaller (1,991) rather than bigger (169), and most differences are under 1 point. A likely (unconfirmed) explanation is that visits diagnosed with more than one of the illnesses are counted once in Combined.
- **Sometimes impossible:** 65 HSA-weeks in 22 HSAs have Combined smaller than one of its own components (e.g., Dimmit, week ending 2024-09-07: COVID 25%, Combined 0%). These are data errors.

**Decision:** Analyze COVID-19, influenza and RSV separately. If a total is needed, compute it from the three columns and label it as a sum.

## Issue 3: Small areas are noisy
Some small rural HSAs show extreme jumps (e.g., Dimmit COVID 25% in one week). The dataset gives percentages but not visit counts, so small denominators can't be identified directly. These areas need care in anomaly detection to avoid false alarms.

## Issue 4: Unclear column names
`percent_visits_smoothed` is smoothed Combined and `percent_visits_smoothed_1` is smoothed influenza. Columns were renamed in the `ed_typed` table (`pct_covid`, `pct_flu`, `pct_rsv`, `pct_combined`).
