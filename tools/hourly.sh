#!/bin/bash
# Hourly ESPN check (J 2026-12-03): DraftKings lines from ESPN's free scoreboard, then everything that reads lines, no odds budget.
source "$(dirname "$0")/ci.sh"; setup_paths
step "ESPN DraftKings lines (free)" bash -c "cd app && python3 espn_odds.py"
step "slates (saved odds + ESPN, no credits)" bash -c "cd app && ODDS_FORCE= ODDS_API_KEY= python3 export_slates.py"
step "line tools" bash -c "cd app && python3 line_tools.py"
step "Price check" python3 models/pricing/price.py
publish; commit "hourly ESPN lines" || echo "commit" >> "$FAILS"; finish
