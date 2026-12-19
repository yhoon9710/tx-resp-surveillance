#!/usr/bin/env bash
# Download Census Vintage 2025 county population estimates (all US counties, ~2 MB)
set -euo pipefail
cd "$(dirname "$0")/.."
curl -fSL -o data/raw/co-est2025-alldata.csv \
  https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv
wc -l data/raw/co-est2025-alldata.csv
