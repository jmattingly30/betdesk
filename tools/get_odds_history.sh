#!/bin/bash
# Download the research odds history (workflow "Odds history pull (research)", models/oddspapi/history_all.py).
# Each pull chunk is its own artifact "odds-history-<run id>" (kept 90 days): this fetches every one into <out dir>.
#   bash tools/get_odds_history.sh <out dir> [sport]     sport = cbb cfb nhl nfl nba mlb (default: all)
# Result: <out>/<sport>/g<k>_<run>.jsonl.gz, k = book group (0 Pinnacle/DK/FD, 1 BetMGM/Caesars/ESPN Bet,
# 2 Fanatics/BetRivers/Hard Rock, 3 bet365/Circa/BetOnline). Read every g<k>_*.jsonl.gz of a sport together.
set -euo pipefail
OUT=${1:?out dir}; SP=${2:-}; R=${GITHUB_REPOSITORY:-jmattingly30/betdesk}; mkdir -p "$OUT"; page=1
while :; do
  ids=$(gh api "repos/$R/actions/artifacts?per_page=100&page=$page" --jq '.artifacts[] | select(.name | startswith("odds-history-")) | select(.expired | not) | .id')
  n=$(gh api "repos/$R/actions/artifacts?per_page=100&page=$page" --jq '.artifacts | length')
  for id in $ids; do
    gh api "repos/$R/actions/artifacts/$id/zip" > "$OUT/a.zip"
    if [ -n "$SP" ]; then unzip -oq "$OUT/a.zip" "$SP/*" -d "$OUT" 2>/dev/null || true; else unzip -oq "$OUT/a.zip" -d "$OUT"; fi
    rm -f "$OUT/a.zip"
  done
  [ "${n:-0}" -lt 100 ] && break; page=$((page + 1))
done
du -sh "$OUT"/* 2>/dev/null || echo "no odds-history artifacts yet"
