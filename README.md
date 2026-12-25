# Texas Respiratory Illness Surveillance

Detecting unusual rises in flu, COVID-19 and RSV across Texas from 4 years of CDC emergency department data, using SQL, Python and the EARS C2 aberration-detection method used in CDC's ESSENCE system, presented in an interactive Tableau dashboard.

**[▶ Interactive dashboard (Tableau Public)](https://public.tableau.com/app/profile/christopher.kim6082/viz/TexasRespiratorySurveillance/Dashboard)**

![Dashboard](results/fig5_dashboard.png)

## Key results (data through the week ending Dec 12, 2026)

- **Flu is rising unusually fast in West Texas and the Panhandle:** 19 of 56 health service areas have an active flu signal, 14 of them in that region. None of the five largest metro areas (Houston, Dallas, Fort Worth, San Antonio, Austin) does.
- **Strongest signal:** Hale–Castro, where 14.5% of emergency department visits were for flu (C2 = 19.3).
- **Local signals give early warning:** in past seasons, local areas signaled a median of 1–3 weeks before the statewide series, and up to 7–8 weeks (flu 2024-25: 26 areas signaled first, median 3 weeks earlier).
- **COVID-19 peaks shrank every season** (4.1% → 3.9% → 3.2% → 1.7% of ED visits) and moved from winter to late summer.
- **Alert tuning cut noise by 70%:** raw EARS C2 produced 3,685 alerts (16.8 a week, too many to act on). Requiring a rise of at least 1 percentage point and counting only the first week of each run left 1,111 new signals (5.0 a week), while keeping the early warning.
- **Two methods agree:** a historical comparison (same weeks in 4 prior seasons) flagged no area, but its closest near-misses (Hale–Castro, Tom Green) are the strongest EARS C2 signals. The historical method is conservative when past seasons vary widely.

## Figures

**Statewide trends, Oct 2022 – Dec 2026**
![Statewide trends](results/fig1_statewide_trends.png)

**Flu this week vs. each area's normal range for this time of year**
![Flu vs normal](results/fig2_flu_vs_normal.png)

**EARS C2 alerts for one area: Tom Green (San Angelo)**
![EARS C2 example](results/fig3_ears_c2_example.png)

**Flu alerts per week, before and after tuning**
![Alert tuning](results/fig4_alert_tuning.png)

## Data

| Source | What | Size |
|---|---|---|
| CDC National Syndromic Surveillance Program, [data.cdc.gov `rdmq-nq56`](https://data.cdc.gov/resource/rdmq-nq56) | Weekly % of ED visits for COVID-19, flu, RSV by Texas county | 56,100 rows: 255 locations × 220 weeks |
| U.S. Census Bureau, Vintage 2025 county population estimates (`co-est2025-alldata.csv`) | Population and FIPS codes | 254 Texas counties |

Raw data is not stored in this repo (`data/` is in `.gitignore`); the download scripts fetch it. Results here use data downloaded on Dec 18, 2026. Re-running downloads newer weeks, so numbers will change.

## Pipeline

| Script | Step |
|---|---|
| `00_download.sh` | Download Texas NSSP data from data.cdc.gov (Socrata API) |
| `01_load_and_qc.py` | Load into DuckDB; check duplicates, missing weeks, invalid values |
| `02_check_combined.py`, `03_combined_coverage.py` | Investigate CDC's "combined" column |
| `04_download_population.sh`, `05_match_population.py` | Census population; match counties on FIPS; population per health service area |
| `06_statewide_trends.py` | Statewide trends and season peaks (Figure 1) |
| `07_above_normal.py` | Historical comparison: this week vs. same weeks in 4 prior seasons (Figure 2) |
| `08_ears_c2.py` | EARS C2 aberration detection for 56 areas + statewide (Figure 3) |
| `09_alert_tuning.py` | Minimum-rise rule and onset-only signals (Figure 4) |
| `10_export_tableau.py` | Export clean CSV files for the Tableau dashboard |

Data-quality notes for every step are in [`docs/qc_log.md`](docs/qc_log.md); findings in [`docs/findings.md`](docs/findings.md).

## Methods

- **Unit of analysis:** CDC reports county values per health service area (HSA), so counties in one HSA share identical numbers. Analysis was done on the 56 reporting HSAs (99.7% of the Texas population); 5 rural HSAs never report.
- **Data quality:** no duplicates, missing weeks or out-of-range values. The "combined" column was dropped: it stops in Sept 2024, and 65 HSA-weeks were logically impossible (combined smaller than a single illness).
- **Record matching:** all 254 counties matched between CDC and Census by 5-digit FIPS, with names cross-checked both ways.
- **Historical comparison:** latest week vs. mean + 2 SD of the same week ±2 weeks in the previous 4 seasons (20 baseline weeks).
- **EARS C2 (weekly adaptation):** baseline = weeks t−3 to t−9 (7 weeks, 2-week guard band); C2 = (value − baseline mean) / max(baseline SD, 0.2); alert if C2 > 3.
- **Tuning:** alert counts only if the rise is ≥ 1 percentage point (0.5 for RSV); only the first week of a consecutive run is a new signal.
- **Dashboard:** Tableau Public, with a county map, a trend chart driven by a parameter action (click a county → its area's trend), and a ranked table of active signals.

## Limitations

- Percentages only: the dataset has no visit counts, so a jump in a small area may reflect few patients.
- Small areas are noisier; neighboring areas rising together is stronger evidence than one area alone.
- After a large peak, the EARS C2 baseline stays high for about 9 weeks, so a quick second wave can be missed.
- Results depend on settings (threshold 3, minimum rise 1 point); the RSV minimum rise of 0.5 had no effect because the SD floor already implies a rise ≥ 0.6.
- The 2022-23 season can't be fully evaluated: the first 9 weeks of data can't be scored.

## Reproduce

```bash
conda create -n resp-surv python=3.11 pandas duckdb matplotlib -c conda-forge
conda activate resp-surv
bash scripts/00_download.sh
python scripts/01_load_and_qc.py
# ... run scripts 02–10 in order
```

## Tools

SQL (DuckDB) · Python (pandas, NumPy, matplotlib) · Bash · Git/GitHub · Tableau Public

## Use of AI tools

I used Claude (Anthropic) as a coding assistant and tutor: to draft scripts, explain methods such as EARS C2, and guide the Tableau build. I ran every script myself and checked the outputs:

- Every script was first tested on synthetic data, then run on the real data.
- Counts were checked against expectations at each step (e.g., 255 locations × 220 weeks = 56,100 rows; 254/254 counties matched; county populations summing to the state total).
- Numbers were cross-checked between steps: 3,758 total alerts − 73 statewide = 3,685 HSA alerts; the 19 flu / 3 COVID-19 / 6 RSV active signals matched across Python, the CSV export and Tableau.
- Figures were compared against the printed tables before committing.
- Design decisions (dropping the combined column, tuning rules, which results to report) were mine, based on the data checks above.
