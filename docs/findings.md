# Findings

## Statewide trends (scripts/06, results/fig1, results/season_peaks.csv)
- COVID-19 peaks shrank every season: 4.11% -> 3.86% -> 3.20% -> 1.72% of ED visits. After 2022-23 the peaks moved from winter to late summer (Aug 2024, 2025, 2026).
- Flu is the largest of the three. Worst season: 2024-25, peak 11.94% (week ending Feb 1, 2025). Flu seasons often have two peaks.
- RSV is smaller (peak 0.84-1.69%). In the 2026-27 season it was still rising as of Dec 12, 2026.

## Areas vs. normal for this time of year (scripts/07, results/fig2, results/above_normal_latest.csv)
Method: each health service area (HSA) compared with its own values in the same weeks (+/- 2) of the 4 previous seasons (20 weeks). Above normal = this week > mean + 2 SD.

Week ending Dec 12, 2026: 0 of 56 HSAs above normal for COVID-19, flu or RSV.

Near-misses (watch list):
- Flu: Tom Green (San Angelo)-Runnels 5.42% vs limit 5.50% (2.55x normal); Hale-Castro 14.52% vs 15.64% (2.50x); Nolan-Mitchell, Taylor (Abilene)-Jones, Howard-Glasscock all > 2x normal.
- RSV: Howard-Glasscock 2.37% vs 2.47% (3.26x); Maverick-Val Verde 1.11% vs 1.12% (2.70x).
- Most near-misses are in West Texas and the Panhandle.

Limitation: past Decembers varied a lot (e.g. very large 2024-25 flu season), so the 2 SD limits are wide. The method rarely gives false alarms but can miss areas at 2-3x their usual level. Most near-miss areas are small (30,000-45,000 people), where numbers are noisier. Next: EARS C2, which compares each week with the weeks just before it to catch sudden rises.

## EARS C2 aberration detection (scripts/08, results/fig3, results/ears_c2_alerts.csv)
Weekly adaptation of EARS C2: baseline = weeks t-3 to t-9 (7 weeks, 2-week guard band); C2 = (this week - baseline mean) / max(baseline SD, 0.2); alert if C2 > 3. Run on 56 HSAs + statewide.
- 3,758 alerts in 36,081 scored area-weeks (~10%). Too many for practical use (alert fatigue): seasonal rises last several weeks and keep beating the baseline. Next: tune (count alert onsets, require a minimum rise).
- Week ending Dec 12, 2026, strongest flu alerts: Hale-Castro 14.52% vs baseline 0.86% (C2 19.3); Tom Green (San Angelo)-Runnels 5.42% vs 0.97% (C2 15.7). Same areas as the historical-comparison near-misses: two methods agree on West Texas.
- Areas with flu alerts are falling (37, 33, 25, 19 over the last 4 weeks); RSV alerts are rising (3, 4, 7, 6).
- Early warning: in 2024-25, 23 HSAs alerted for flu before the statewide series, median 5 weeks earlier (max 8). Other seasons and illnesses: about 2-3 weeks. 2022-23 can't be judged (first 9 weeks unscorable).
- Small areas do not alert more than large ones (flu: 12.8% vs 14.1% of weeks), because C2 scales by each area's own SD. RSV is the exception (5.6% vs 3.7%).

## Alert tuning (scripts/09, results/fig4, results/active_signals.csv, results/alert_tuning_summary.csv)
Rules on top of raw EARS C2 alerts: (1) minimum rise of 1.0 percentage point above the baseline mean (0.5 for RSV); (2) count only the first week of each run of alerts ("new signal").
- 56 HSAs: 3,685 raw alerts -> 3,142 after the minimum rise -> 1,111 new signals (30%). Across Texas: 16.8 alerts per week -> 5.0 new signals per week.
- RSV rule removed nothing: the 0.2 SD floor already forces any C2 > 3 alert to rise at least 0.6 points. A higher RSV limit is a possible next step.
- Early warning kept: e.g. flu 2024-25, 26 HSAs signaled a median 3 weeks (max 7) before the statewide series.
- Week ending Dec 12, 2026: 19 active flu signals, about 14 in West Texas and the Panhandle (Amarillo, Lubbock, Midland, Odessa, El Paso, Abilene, San Angelo, Hale-Castro at 14.5%); none in the Houston, Dallas, Fort Worth, San Antonio or Austin HSAs. Longest runs: Nacogdoches-Shelby 8 weeks, Amarillo and Anderson-Cherokee 7. 3 new COVID signals (largest Gaines-Andrews) and 6 RSV signals. Gaines-Andrews (~43,000 people) is active for all three illnesses.
- Dec 2022 spike in Figure 4 is an artifact: the first scorable week, when flu was already high everywhere.
