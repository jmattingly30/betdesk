#!/bin/bash
# CBB referee crew near-tip update (J 2026-12-07). ESPN lists crews ~15-30 min before tip; models/cbb_game/crew.py looks for
# crews of games starting in the next 75 minutes (and logs yesterday's finished games once a day for the ratings). Only when a
# new crew shows up does it re-project CBB (live.py reads crew/today.json), re-run the price check and publish. No odds budget.
source "$(dirname "$0")/ci.sh"; setup_paths
out="${RUNNER_TEMP:-/tmp}/crew.log"
step "referee crews (ESPN, free)" bash -c "python3 models/cbb_game/crew.py near | tee '$out'"
if grep -q CHANGED "$out"; then
  step "CBB projection with crews" python3 models/cbb_game/live.py
  step "Price check" python3 models/pricing/price.py
  publish
fi
commit "CBB referee crews" || echo "commit" >> "$FAILS"; finish
