#!/bin/bash
# Hourly ESPN check (J 2026-12-03): DraftKings lines from ESPN's free scoreboard, then everything that reads lines, no odds budget.
source "$(dirname "$0")/ci.sh"; setup_paths
step "ESPN DraftKings lines (free)" bash -c "cd app && python3 espn_odds.py"
# MLB (2026-12-04): J's app re-ran every 30 min so lineups and starter changes reached the projection; rerun it hourly here
# (no odds credits; off-season it finds no games and exits in seconds)
step "MLB slate (J's efficiency model)" timeout 12m node models/mlb/live.js
step "slates (saved odds + ESPN, no credits)" bash -c "cd app && ODDS_FORCE= ODDS_API_KEY= python3 export_slates.py"
step "line tools" bash -c "cd app && python3 line_tools.py"
# CBB referee crews (J 2026-12-07): crews post ~15-30 min before tip; re-project CBB when one appeared (crew.yml covers the other slots)
step "referee crews (ESPN, free)" bash -c "if python3 models/cbb_game/crew.py near | grep -q CHANGED; then python3 models/cbb_game/live.py; fi"
# NHL list (2026-12-31): take off players ESPN now has Out, IR or Suspended; parlays read the same list, so rebuild them if it changed
step "NHL players who can't play (ESPN, free)" bash -c "if python3 models/news/nhl_out.py | tee /dev/stderr | grep -q CHANGED; then python3 models/parlay/suggest.py > /dev/null; fi"
step "Price check" python3 models/pricing/price.py
# Watchlist angles on the new prices; uses the last news sweep (morning/noon/night) and grades finished games
step "Watchlist angle flags" python3 models/angles/flags.py
step "Rule cards (plan vs live for every angle)" python3 models/angles/cards.py
# Team news (2026-12-31): headlines and roster moves for the game pages, information only; keeps a first-seen log for later tests
step "Team news (ESPN, free)" python3 models/news/collect.py
publish; commit "hourly ESPN lines" || echo "commit" >> "$FAILS"; finish
