#!/usr/bin/env bash
# Start both recorders a few minutes before 07:00 UTC. They stop by
# themselves at 08:00 UTC. Logs go to logs/<venue>_<date>.log.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
DAY=$(date -u +%F)
python scripts/record_kalshi.py --date "$DAY" >> "logs/kalshi_${DAY}.log" 2>&1 &
python scripts/record_deribit.py --date "$DAY" >> "logs/deribit_${DAY}.log" 2>&1 &
wait
