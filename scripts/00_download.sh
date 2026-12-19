#!/usr/bin/env bash
# Download Texas rows of CDC NSSP ED visit data (dataset rdmq-nq56).
# Run from the project folder:   bash scripts/00_download.sh
set -euo pipefail
mkdir -p data/raw
curl -G "https://data.cdc.gov/resource/rdmq-nq56.csv" \
  --data-urlencode "\$where=geography='Texas'" \
  --data-urlencode "\$limit=100000" \
  -o "data/raw/nssp_ed_texas_$(date +%Y-%m-%d).csv"
