#!/bin/bash
# News sweep near game time (J 2026-12-30). The Cloudflare Worker starts this every 20 minutes, 8:05 am to 8:25 pm Denver.
# 1. Rescan ESPN's free injury feed (models/injuries/scan.py), which also keeps the point-in-time archive (log.jsonl).
# 2. models/injuries/near.py: did a status change for a team that plays soon? NBA within 4 h, NFL within 2 h (inactives).
# 3. Only then re-project that league and publish. Otherwise commit just the injury files, and only if a status changed.
# Measured 2026-12-30 (sports-research#12): before this, 17% of NBA status changes and 46% of NFL outs reached ESPN before the
# game but after our last scan. No odds budget. NFL props are not rebuilt here (they need the full nflverse download).
source "$(dirname "$0")/ci.sh"; setup_paths
out="${RUNNER_TEMP:-/tmp}/near.log"
step "injury scan (ESPN, free)" python3 models/injuries/scan.py
step "who plays soon with changed news" bash -c "python3 models/injuries/near.py | tee '$out'"
TODAY=$(TZ=$TZ_LOCAL date +%F)
if grep -q "REPROJECT NBA" "$out"; then
  step "NBA projection with the new news (nba_game live)" python3 models/nba_game/live.py
  sh_step "NBA props with the new news" "python3 app/export_nba_props.py $TODAY /tmp/claude-0/nba_props.json --games models/injuries/nba_games.csv && (python3 app/add_recent.py NBA /tmp/claude-0/nba_props.json || python3 app/add_recent.py NBA /tmp/claude-0/nba_props.json) && cp /tmp/claude-0/nba_props.json app/data/nba_props.json"
fi
if grep -q "REPROJECT NFL" "$out"; then
  NFLDL=/tmp/claude-0/nfldl; mkdir -p $NFLDL
  sh_step "NFL game model with the new outs" "curl -sSfL --retry 4 -o $NFLDL/games.csv https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv && python3 app/export_games.py $NFLDL/games.csv"
  sh_step "NFL projection + sim with the new outs" "cd models/rebuild/shadow && DL=${RUNNER_TEMP:-/tmp} NO_GRADE=1 python3 shadow.py nfl && cd $SA && python3 app/export_projections.py"
  step "NFL projection re-priced (nfl_game live)" python3 models/nfl_game/live.py
fi
if grep -q "REPROJECT" "$out"; then
  step "Price check" python3 models/pricing/price.py
  publish; commit "news near start" || echo "commit" >> "$FAILS"
elif python3 -c "import json,sys; sys.exit(0 if json.load(open('app/data/injuries.json')).get('changes') else 1)" 2>/dev/null; then
  commit "injury news (archive only)" || echo "commit" >> "$FAILS"     # status changes for later games: archive, no re-projection
else
  git -C "$GITHUB_WORKSPACE" checkout -- app/data/injuries.json models/injuries 2>/dev/null; echo "no status changes; nothing to commit"
fi
finish
