#!/bin/bash
# Morning chain, per app/routines/morning_chain.md parts A-E. MLB (B7) runs J's Apps Script code here (models/mlb/live.js), not from Drive.
source "$(dirname "$0")/ci.sh"; setup_paths
TODAY=$(TZ=$TZ_LOCAL date +%F); DOW=$(TZ=$TZ_LOCAL date +%u)   # 1=Mon .. 7=Sun
DL=/tmp/claude-0; mkdir -p $DL/nhldl $DL/nbadl $DL/nfldl
SW="${RUNNER_TEMP:-/tmp}/sweep.log"

# A. odds sweep in the background; B runs meanwhile (tennis sweep held 2026-11-11, J: tennis off the desk)
# CFB last + OP_DEADLINE_MIN=110 (2026-11-07: the Saturday CFB sweep ran 1h50m and starved CBB/NBA/NHL); unreached CFB games keep old lines, noon Odds API covers CFB
# 2026-11-20 (J): OddsPapi free plan no longer prices upcoming games; props now come from its live endpoint, Pinnacle +
# DraftKings (2 billed requests, budget-paced in op_live.py), and game lines from The Odds API in C2 (every sport in season except NFL, which the NFL pulls cover; J 2026-12-03)
# BACKUP=1 (backup.yml, J 2026-12-01): rerun everything except the odds pulls. No OddsPapi sweep, no Odds API pull in C2:
# the slates reuse the odds already saved in app/data/odds (under 30 h old), and the workflow passes no odds keys at all.
BACKUP="${BACKUP:-0}"
if [ "$BACKUP" = 1 ]; then echo "backup run: no odds pulls" > "$SW"; SWEEP=""
else ( cd "$SA/app" && python3 op_live.py --live NFL NBA NHL CFB CBB ) > "$SW" 2>&1 & SWEEP=$!; fi

# B. projections
step "B0 past props" python3 app/past_props.py
# injury news (J 2026-11-06): ESPN injury feed -> outs/questionable for NBA props, NBA projection, NFL props. Never fails the
# chain; with no scan the exporters run without injury input as before.
rm -f "$SA"/models/injuries/nba_games.csv "$SA"/models/injuries/nfl_overrides.csv
step "B0a injury scan" python3 models/injuries/scan.py
NBA_INJ=""; [ -s "$SA"/models/injuries/nba_games.csv ] && NBA_INJ="--games models/injuries/nba_games.csv"
NFL_OV=models/nfl-player/overrides.csv; [ -s "$SA"/models/injuries/nfl_overrides.csv ] && NFL_OV=models/injuries/nfl_overrides.csv
sh_step "B1 NHL props" "cd models/nhl-player && python3 fetch_data.py $DL/nhldl 2027 2027 && curl -sSfL -o $DL/nhldl/sched_2027.parquet https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nhl_schedules/nhl_schedule_2027.parquet && python3 project.py $DL/nhldl $DL/nhl_props.json 2 && cd $SA && python3 app/add_recent.py NHL $DL/nhl_props.json && cp $DL/nhl_props.json app/data/nhl_props.json"
# B1a (2026-12-31): players ESPN lists as Out, IR or Suspended since their last game come off the NHL list. Free.
step "B1a NHL players who can't play" python3 models/news/nhl_out.py
sh_step "B2 NBA props" "for y in \$(seq 2015 2027); do curl -sSfL -o $DL/nbadl/pb_\$y.parquet https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_player_boxscores/player_box_\$y.parquet || exit 1; done; (cd models/nba-player && python3 build_dataset.py $DL/nbadl .) && python3 app/export_nba_props.py $TODAY $DL/nba_props.json $NBA_INJ && (python3 app/add_recent.py NBA $DL/nba_props.json || python3 app/add_recent.py NBA $DL/nba_props.json) && cp $DL/nba_props.json app/data/nba_props.json"
curl -sSfL -o $DL/nfldl/games.csv https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv || echo "nflverse games.csv" >> "$FAILS"
if [ "$DOW" != 1 ]; then
  sh_step "B3 NFL props" "(cd models/nfl-player && python3 fetch_data.py $DL/nfldl 2026 && python3 build_dataset.py $DL/nfldl . && python3 apv_features.py $DL/nfldl .) && python3 app/export_nfl_props.py $DL/nfldl 2026 reg $DL/nfl_props.json --overrides $NFL_OV && (python3 app/add_recent.py NFL $DL/nfl_props.json || python3 app/add_recent.py NFL $DL/nfl_props.json) && cp $DL/nfl_props.json app/data/nfl_props.json"
fi
step "B3a NFL shadow grading" python3 models/nfl-player/shadow.py
step "B4 NFL team games" python3 app/export_games.py $DL/nfldl/games.csv
# B4a coach grades from the same games.csv (J 2026-11-11: the Data tab showed them stale since Oct 5, with 2025 coaches for ARI/ATL/BUF)
step "B4a NFL coach grades" python3 models/team_ratings/nfl/export_coach_grades.py $DL/nfldl/games.csv
step "B5 CBB v2 (in-season ratings refresh + live_cbb)" bash models/rebuild/basketball/cbb_live/refresh_cbb.sh
if [ "$DOW" = 7 ]; then
  sh_step "B6 CFB v3 weekly rebuild" "cd models/cfb_epa_ratings && curl -sSfL -o pbp_2026.parquet https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_cfb_pbp/play_by_play_2026.parquet && curl -sSfL -o sched_2026.csv https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_2026.csv && D=../team_ratings/data && python3 build.py \$D/cfb_games.parquet \$D/cfb_team_games_epa.csv \$D/cfb_returning.csv . pbp_2026.parquet sched_2026.csv --roster roster_prior.csv && python3 export_app.py"
  sh_step "B6b CFB QB APV (shadow, roadmap step 4)" "python3 models/cfb_game/qb_apv.py models/cfb_epa_ratings/pbp_2026.parquet"
fi
# B6a CFB v2 (CFBD) Mon and Thu, or whenever cfb_v2.json is 4+ days old (J 2026-11-11: the separate cfb-v2 schedule skipped Mon 11-09)
if { [ "$BACKUP" != 1 ] && { [ "$DOW" = 1 ] || [ "$DOW" = 4 ]; }; } || python3 -c "import json,sys,datetime as d;m=json.load(open('$SA/app/data/cfb_v2.json'))['made'][:10];sys.exit(0 if (d.date.today()-d.date.fromisoformat(m)).days>=4 else 1)"; then
  # week lookup retries with backoff; if every try fails the step fails with a clear message (2026-11-19: one 503 left WK empty)
  sh_step "B6a CFB v2" "WK=\$(python3 tools/cfb_week.py) && echo \"CFB v2 week \$WK\" && cd models/cfb_ppa_j && python3 export_v2_ratings.py 2026 \$WK && cp cfb_v2.json $SA/app/data/cfb_v2.json"
fi
# B7 MLB (2026-11-25): J's live app code, unchanged, writes app/data/mlb_slate.json (no API credits; off-season = no games)
step "B7 MLB slate (J's efficiency model)" node models/mlb/live.js
# B8a NBA game 2.3 (J 2026-12-07): offense/defense RAPM ratings for the line-up layer, refit on the 1st of each month (no-op
# other days; downloads this season's ESPN play-by-play from sportsdataverse, ~10 s). models/nba_game/live.py runs without the
# layer if this fails.
step "B8a NBA RAPM ratings (monthly refit)" python3 models/nba_game/rapm_layer.py refit
sh_step "B8 NBA lineups + shadow projections" "cd models/rebuild/basketball && python3 live_lineup.py && cd ../shadow && DL=${RUNNER_TEMP:-/tmp} python3 shadow.py nba nfl nhl cbb"

# C. after the sweep
if [ -n "$SWEEP" ]; then
  wait $SWEEP || echo "A op_live sweep" >> "$FAILS"
  echo "::group::sweep log"; cat "$SW"; echo "::endgroup::"
  grep -q "failed:" "$SW" && echo "A sweep printed failed: lines" >> "$FAILS"
  # J 2026-12-03: NFL game lines from the Odds API only on the NFL pulls (Sun 20:45, Tue 15:30), not every morning (~60 credits a
  # month back for research). Other mornings NFL keeps the NFL pull's reply while it is under 30 h old, then takes Pinnacle +
  # DraftKings from the OddsPapi live pull (free, export_slates.live_events).
  step "C2 slates (Odds API game lines, every sport in season but NFL: 3 credits each)" bash -c "cd app && ODDS_FORCE=CFB,CBB,NBA,NHL,MLB python3 export_slates.py"
else
  step "C2 slates (saved odds, no credits)" bash -c "cd app && ODDS_FORCE= ODDS_API_KEY= python3 export_slates.py"
fi
step "C4 line tools" python3 app/line_tools.py
step "C4d CBB projection + tiers" bash -c "python3 models/cbb_game/live.py && python3 models/cbb_game/grade.py"
step "C4e NFL projection + tiers" bash -c "python3 models/nfl_game/live.py && python3 models/nfl_game/grade.py $DL/nfldl/games.csv"
step "C4f NBA projection + tiers" bash -c "python3 models/nba_game/live.py && python3 models/nba_game/grade.py"
# C4g2 NHL game 3.1 (J 2026-12-08): skater RAPM ratings for the line-up layer, refit on the 1st of each month (no-op other
# days; downloads 4 seasons of NHL play-by-play from sportsdataverse, ~40 s). live.py falls back to NHL game 3.0 if this fails.
step "C4g2 NHL RAPM ratings (monthly refit)" python3 models/nhl_game/rapm_layer.py refit ${RUNNER_TEMP:-/tmp}
step "C4h NHL projection (sim)" bash -c "python3 models/nhl_game/live.py ${RUNNER_TEMP:-/tmp} && python3 models/nhl_game/grade.py ${RUNNER_TEMP:-/tmp}"
step "C4a CFB usage" bash -c "cd models/oddspapi && python3 cfb_usage.py"
step "C4b CFB v4 ratings" bash models/rebuild/football/cfb_gap/live/run_live.sh
step "C4g CFB projection + tiers" bash -c "python3 models/cfb_game/live.py && python3 models/cfb_game/grade.py"
step "C4c projections export" python3 app/export_projections.py
step "C4h Watch the sim" python3 models/sims/build.py NBA CBB NFL CFB
step "C6 parlays + promo" bash -c "python3 models/parlay/suggest.py && python3 models/promo/promo.py"
step "C7 snapshots" bash -c "node models/grading/snap_games.js && node models/grading/snap_flags.js"
# C7a (J 2026-11-25, desk simplification step 1): one price check for every sport, in SHADOW -> app/data/priced_bets.json
# C7 refit (step 2, Mondays): trust per sport x market x timing from last week's graded price checks, before pricing today
if [ "$DOW" = 1 ]; then step "C7 trust refit (weekly)" python3 models/pricing/refit.py; fi
step "C7a price check (shadow)" python3 models/pricing/price.py
# C7b Watchlist angles (J 2026-12-16): ESPN news sweep (head-coach exits, QB news, forecasts) then flags + paper tracking. Free.
step "C7b news sweep" python3 models/angles/news.py
step "C7c Watchlist angle flags" python3 models/angles/flags.py $DL/nfldl/games.csv
step "C7d Rule cards (plan vs live for every angle)" python3 models/angles/cards.py
step "C8 grade" python3 models/grading/grade.py
step "C8a grade the price check (Bet/Lean/Pass, guards, big dogs)" python3 models/pricing/grade.py
step "C8b player props vs the close (daily, free: graded props + true closes)" python3 models/pricing/props_close.py
step "C8b Monitor data" python3 models/pricing/monitor.py

# D. publish = commit; E. report = the job fails if any step failed
publish; commit "$([ "$BACKUP" = 1 ] && echo 'morning backup (no odds pulls)' || echo 'morning chain')" || echo "commit" >> "$FAILS"; finish
