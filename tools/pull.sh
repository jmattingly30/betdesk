#!/bin/bash
# Noon / night / NFL pulls, per app/routines/odds_pulls.md. Usage: tools/pull.sh noon|night|nfl|nflinj
# nflinj (J 2026-12-04, Sunday 9 am MT): no odds budget at all; ESPN injuries + ESPN DraftKings lines, NFL game model, sim, price check
source "$(dirname "$0")/ci.sh"; T="$1"; setup_paths
case "$T" in
  # 2026-11-20 (J): props from OddsPapi's live endpoint, Pinnacle + DraftKings, 2 billed requests per pull (budget-paced);
  # game lines from The Odds API, which only the morning chain (all sports) and NFL pulls (NFL) spend credits on
  # J 2026-12-03 (look-ahead): the same 2 requests also carry each league's game lines (up to 5 leagues per request), so CBB and
  # CFB ride along free; op_live.py saves Pinnacle + DraftKings game lines for games the morning Odds API pull had no line for
  noon)  step "OddsPapi live props NFL NBA NHL + early game lines (CBB CFB too)" bash -c "cd app && python3 op_live.py --live NFL NBA NHL CFB CBB" ;;
  night) step "OddsPapi live props NFL NBA NHL CFB + early game lines (CBB too)" bash -c "cd app && python3 op_live.py --live NFL NBA NHL CFB CBB" ;;
  nfl)   step "OddsPapi live props NFL" bash -c "cd app && python3 op_live.py --live NFL" ;;
  nflinj) step "ESPN DraftKings lines (free)" bash -c "cd app && python3 espn_odds.py" ;;
  *) echo "unknown pull $T"; exit 2 ;;
esac
step "injury scan (NBA projection sees news since the morning)" python3 models/injuries/scan.py
# J 2026-12-04 (Purdy/Skattebo): the NFL game score and sim take ESPN's Out/Doubtful on top of the daily nflverse report
# (models/injuries/nfl_overlay.py) and are re-projected on every pull, not only in the morning. Free: ESPN + nflverse files.
NFLDL=/tmp/claude-0/nfldl; mkdir -p $NFLDL
sh_step "NFL game model with the latest outs" "curl -sSfL --retry 4 -o $NFLDL/games.csv https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv && python3 app/export_games.py $NFLDL/games.csv"
sh_step "NFL projection + sim with the latest outs" "cd models/rebuild/shadow && DL=${RUNNER_TEMP:-/tmp} NO_GRADE=1 python3 shadow.py nfl && cd $SA && python3 app/export_projections.py"
if [ "$T" != nfl ] && [ "$T" != nflinj ]; then step "MLB slate before the game slates (lineups posted since the morning; finals for grading)" node models/mlb/live.js; fi
if [ "$T" = nfl ]; then step "slates (Odds API NFL lines: 3 credits)" bash -c "cd app && ODDS_FORCE=NFL python3 export_slates.py"
else step "slates (no Odds API credits; morning lines reused)" bash -c "cd app && env -u ODDS_API_KEY python3 export_slates.py"; fi
step "line tools" bash -c "cd app && python3 line_tools.py"
if [ "$T" = noon ] || [ "$T" = night ]; then step "CBB projection re-priced (cbb_game live)" python3 models/cbb_game/live.py; fi
step "NFL projection re-priced (nfl_game live)" python3 models/nfl_game/live.py
if [ "$T" = noon ] || [ "$T" = night ]; then step "NBA projection re-priced (nba_game live)" python3 models/nba_game/live.py; fi
if [ "$T" = noon ] || [ "$T" = night ]; then step "NHL sim (re-logged on the new lines)" python3 models/nhl_game/live.py ${RUNNER_TEMP:-/tmp}; fi
if [ "$T" = night ]; then step "CFB usage" bash -c "cd models/oddspapi && python3 cfb_usage.py"; fi
if [ "$T" = noon ] || [ "$T" = night ]; then step "CFB projection re-priced (cfb_game live)" python3 models/cfb_game/live.py; fi
# Tennis projection + tiers and grading held (J 2026-11-11: tennis off the desk; models/tennis_match kept for later)
if [ "$T" != nflinj ]; then step "Guest prop picks (headless desk)" node models/grading/snap_flags.js --picks-only; fi
step "Price check (shadow, desk simplification step 1)" python3 models/pricing/price.py
# Watchlist angles (J 2026-12-16): ESPN news sweep + flags + paper tracking (free)
step "news sweep (ESPN headlines + forecasts)" python3 models/angles/news.py
step "Watchlist angle flags" python3 models/angles/flags.py $NFLDL/games.csv
step "Rule cards (plan vs live for every angle)" python3 models/angles/cards.py
if [ "$T" = nfl ] || [ "$T" = nflinj ]; then step "Watch the sim (NFL)" python3 models/sims/build.py NFL; else step "Watch the sim" python3 models/sims/build.py NBA CBB NFL CFB; fi
publish; commit "$T pull" || echo "commit" >> "$FAILS"; finish
