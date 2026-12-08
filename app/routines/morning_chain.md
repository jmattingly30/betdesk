# Bet Desk morning chain (one fresh session, daily 6:30 am Mountain)

> **2026-11-20 FEED SPLIT (J).** OddsPapi's free plan stopped pricing upcoming games (`/historical-odds` 403 RESTRICTED_ACCESS).
> Props: `python3 op_live.py --live <sports>` = OddsPapi live endpoint, Pinnacle + DraftKings (most distinct props), 2 billed
> requests per pull, paced to the 250/month limit. Game lines: The Odds API (10 books incl. Pinnacle, 3 credits per sport):
> morning `ODDS_FORCE=1 python3 export_slates.py` (all 5 sports incl. NHL -> data/odds/NHL.json), NFL pulls `ODDS_FORCE=NFL`,
> noon/night `env -u ODDS_API_KEY` (reuse the morning lines). The steps below that run op_live.py without `--live` are out of date;
> GitHub's tools/morning.sh and tools/pull.sh are the source of truth.

J 2026-10-29: one short session on a smaller model does the morning odds pull, the NFL props build and the
props refresh in one run, so the desk is fresh by about 7:45 and the Bet Desk thread stays free for J.
It replaced three scheduled tasks: the morning odds pull, "Bet Desk NFL props build" (trig_016RWNGAevSphRweZfypFP11)
and "Bet Desk props refresh" (trig_01KpmS38qyg6gExqsVC1EEfo). The scheduled task's prompt only says "follow this file",
so the Bet Desk thread changes the steps here, never in the task.

Rules: work in /mnt/project-files/sports-analytics; run each Python step in its own Bash call starting with
`cd /mnt/project-files/sports-analytics` (never chain later steps after a cd). Never print or store API keys.
No model math changes, no MLB model changes. Today = the date in America/Denver.

## A. Start the odds sweep in the background (about 100 min with CBB in season; the key is free during it)
Setup first: `python3 -m pip install -q pyarrow pandas numpy scipy statsmodels scikit-learn lightgbm requests`.
A1. `cd /mnt/project-files/sports-analytics/app && OP_DEADLINE_MIN=110 python3 op_live.py NFL NBA CBB NHL CFB` with run_in_background (timeout 7200000).
    CFB goes last and OP_DEADLINE_MIN=110 stops it cleanly before the 2-hour kill (2026-11-07: the Saturday CFB sweep ran 1h50m and the kill lost CBB/NBA/NHL);
    unreached CFB games keep the previous file's lines and the noon Odds API pull covers CFB.
    All 12 books, NFL/CFB/NBA/CBB/NHL game lines plus NFL/NBA/NHL props; it holds data/odds/oddspapi.lock. Took ~100 min on 11-01 (CFB + CBB).
A2. HELD (J 2026-11-11): tennis is off the desk because its pulls kept failing. Do not run `op_live.py TENNIS`; the code and
    app/data/odds/tennis.json stay for when tennis comes back.
Do part B while it runs. Never poll with sleep; you are woken when it exits.

## B. Projections (no odds needed), while the sweep runs
B0. `python3 app/past_props.py` FIRST, before any props file is replaced (last 3 days of NHL/NBA players). Publish past_props.json.
B0a. Injury scan (J 2026-11-06): `python3 models/injuries/scan.py` (ESPN injury feed, free, ~5 s) -> app/data/injuries.json
    (publish it), models/injuries/nba_games.csv and models/injuries/nfl_overrides.csv; status changes appended to
    models/injuries/log.jsonl. Then B2 adds `--games models/injuries/nba_games.csv` to export_nba_props.py and B3 uses
    `--overrides models/injuries/nfl_overrides.csv` (J's manual rows + ESPN outs) instead of models/nfl-player/overrides.csv;
    if either file is missing or empty, run B2/B3 as before. NBA projection (live_future_nba.py) reads injuries.json itself.
    Manual calls: models/injuries/manual.json (expire after 'until'). The scan never fails the chain.
B1. NHL: models/nhl-player fetch_data.py /tmp/claude-0/nhldl 2027 2027; re-download sched_2027.parquet
    (curl -L -o /tmp/claude-0/nhldl/sched_2027.parquet https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nhl_schedules/nhl_schedule_2027.parquet);
    project.py /tmp/claude-0/nhldl <json> 2; app/add_recent.py NHL <json>; copy to app/data/nhl_props.json.
B2. NBA: download every season 2015-2027 as /tmp/claude-0/nbadl/pb_YYYY.parquet from
    https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_player_boxscores/player_box_YYYY.parquet,
    then (cd models/nba-player && python3 build_dataset.py /tmp/claude-0/nbadl .); app/export_nba_props.py <today> <json>
    ("if he plays" projections); add_recent.py NBA (rerun once on FileNotFoundError; copy only after it succeeds) -> app/data/nba_props.json.
B3. NFL props, Tuesday to Sunday only (J 2026-10-28; skip Mondays): download nflverse games.csv
    (https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv) to /tmp/claude-0/nfldl/games.csv; week = the week of
    the next 2026 regular-season game with no result; (cd models/nfl-player && python3 fetch_data.py /tmp/claude-0/nfldl 2026);
    (cd models/nfl-player && python3 build_dataset.py /tmp/claude-0/nfldl . && python3 apv_features.py /tmp/claude-0/nfldl .); python3 app/export_nfl_props.py /tmp/claude-0/nfldl 2026 <week> /tmp/claude-0/nfl_props.json --overrides models/nfl-player/overrides.csv
    (J 2026-11-05: starting-QB overrides for props; game-model QB overrides live in models/team_ratings/nfl/qb_overrides.json);
    python3 app/add_recent.py NFL /tmp/claude-0/nfl_props.json (rerun once on FileNotFoundError); copy to app/data/nfl_props.json.
    Spot-check a few teams' opponents against games.csv for that week.
B3a. Every day: python3 models/nfl-player/shadow.py (grading only; needs statsmodels).
B4. Every day: download games.csv fresh (as in B3) and python3 app/export_games.py /tmp/claude-0/nfldl/games.csv (about 2 min).
    Check its "starters changed from games.csv" and "NFL QB changes" lines look sane (a few teams, each under about 8 points).
B4a. Every day (J 2026-11-11, the Data tab showed coach grades stale since Oct 5): `python3 models/team_ratings/nfl/export_coach_grades.py /tmp/claude-0/nfldl/games.csv`
    -> app/data/nfl_coaches.json (seconds; current head coach per team and grades from the same games.csv as B4).
B5. Every day (J 2026-11-02 CBB projection rollout; was Mon/Thu, daily so every newly posted CBB game gets the projection): `bash models/rebuild/basketball/cbb_live/refresh_cbb.sh` (2026-11-06 in-season switch, score rebuild thread: downloads this season's box scores, rebuilds
    ratings in cbb_live/, then runs live_cbb.py; about 25 min, run_in_background) -> app/data/cbb_v2.json. Without it live_cbb.py uses stale ratings.
B6. Sundays (and any day pbp_2026.parquet gained a full week since the last rebuild): CFB v3 rebuild per the "Weekly refresh" block
    in models/cfb_epa_ratings/README.md (pbp_2026.parquet + cfb_schedules_2026.csv, build.py --roster roster_prior.csv, export_app.py) -> cfb_model.json.
    B6b (same day, after B6): `python3 models/cfb_game/qb_apv.py models/cfb_epa_ratings/pbp_2026.parquet` -> models/cfb_game/apv/qb_apv.json (QB APV to date; step 4 SHADOW for CFB missing-QB sizes, J 2026-11-16).
    The CBB ratings rebuild (models/cbb_tempo/export_app.py) waits until ~8 games per team (late November).
B7. MLB (2026-11-25): `node models/mlb/live.js` runs J's live Apps Script code (models/mlb/app, unchanged) and writes
    app/data/mlb_slate.json (games + finals with pregame projections for grade.py). Published like the other data files.
B8. The projection (J 2026-10-30 redesign, the rebuild shown beside the desk model on every game card): NBA lineup feed
    `cd /mnt/project-files/sports-analytics/models/rebuild/basketball && python3 live_lineup.py` (about 8 min, run_in_background),
    then `cd /mnt/project-files/sports-analytics/models/rebuild/shadow && DL=<scratchpad> python3 shadow.py nba nfl nhl cbb`
    (one sport at a time if it runs long). Writes shadow/history.json + report.json.

## C. After the sweep exits
C1. Check op_live's output: every sport with games printed "N games from OddsPapi". Note any "failed:" line.
C2. `python3 app/export_slates.py` (Odds API credits only for a sport whose sweep failed or is over 6 h old; CBB never before 2026-11-02).
    If a sport with games shows 0 lines, note it for the report.
C3. Credits: read the highest "used" and lowest "left" across app/data/odds/*.json (strings; convert), compare with yesterday in
    models/grading/odds_credits.json and append {date, used, left}. The noon pull spends 3 to 6 a day, so expect 0 to 15. If used rose
    more than 20 in a day or left is under 60, report the numbers and which sport printed "<SP> odds pulled".
C4. `python3 app/line_tools.py`.
C4d. CBB projection + price check (J 2026-11-02, after B5 and C2): `python3 models/cbb_game/live.py` -> app/data/cbb_game.json. It prints games, tiers and
    'teams without tier match'; report if it errors or prints 0 games with lines while CBB has lines.
    Then `python3 models/cbb_game/grade.py` (ESPN finals -> models/cbb_game/history/grade.json: projection team-score miss, old price-check tiers win/ROI/CLV by tier).
C4e. NFL projection + price check (J 2026-11-05 rollout, after B8 shadow.py and C2): `python3 models/nfl_game/live.py` -> app/data/nfl_game.json. It prints games,
    tiers and the slate total guard; report if it errors or prints 0 games with lines while NFL has lines. Then
    `python3 models/nfl_game/grade.py /tmp/claude-0/nfldl/games.csv` (nflverse finals -> models/nfl_game/history/grade.json).
B8a. NBA RAPM ratings (NBA game 2.3, J 2026-12-07): `python3 models/nba_game/rapm_layer.py refit` (monthly refit on the 1st, no-op other days).
C4f. NBA projection + price check (J 2026-11-05 rollout, after B8 live_lineup.py + shadow.py nba and C2): `python3 models/nba_game/live.py` (about 1 min; needs scipy)
    -> app/data/nba_game.json. It prints games, lineup feed True/False, data-through date, tiers and the slate total gap; report if it errors, prints
    0 games with lines while NBA has lines, or 'data through' is 2+ days before yesterday. Then `python3 models/nba_game/grade.py` (-> models/nba_game/history/grade.json).
C4a. `cd /mnt/project-files/sports-analytics/models/oddspapi && python3 cfb_usage.py` (J 2026-10-29: rebuilds app/data/cfb_usage.json, the CFB usage prior and missing-star flags, from this sweep's CFB props).
C4b. CFB projection: `bash /mnt/project-files/sports-analytics/models/rebuild/football/cfb_gap/live/run_live.sh` (writes app/data/cfb_live.json).
C4g. CFB projection + price check (J 2026-11-05 rollout, after C4a and C4b): `python3 models/cfb_game/live.py` (about 15 s) -> app/data/cfb_game.json. It prints games, tiers,
    usage matches and every missing starter it priced ('OUT ...'); report if it errors or prints 0 games with lines while CFB has lines. Manual absences live in
    models/cfb_game/absences.json (team, player, kind qb/skill, until date). Then `python3 models/cfb_game/grade.py` (-> models/cfb_game/history/grade.json).
C4g2. NHL RAPM ratings (NHL game 3.1, J 2026-12-08): `python3 models/nhl_game/rapm_layer.py refit <scratchpad>` (monthly refit on the 1st, no-op other days; ~40 s). NHL live.py publishes 3.0 if the ratings are missing.
C4h. NHL sim (2026-11-16, after C2): `python3 models/nhl_game/live.py <scratchpad> && python3 models/nhl_game/grade.py <scratchpad>` (about 30 s; downloads this
    season's play-by-play) -> app/data/nhl_game.json (with the grade inside), models/nhl_game/history/log.jsonl + grade.json. On the desk since 2026-11-17 (NHL Games tab): publish nhl_game.json in D.
C4c. `python3 app/export_projections.py` (after B8 and C4b) -> app/data/projections.json.
C4h. Watch the sim (J 2026-11-06, after C4d-C4g): `python3 models/sims/build.py` (about 1 min; no numba needed) -> app/data/sims_{nba,cbb,nfl,cfb,tennis}.json.
    It prints one audit line per sport; report a sport that errors or says 'off the projection' for more than a few games.
C5. Props files: for each app/data/odds/props_{NFL,NBA,NHL}.json made in the last 30 hours, count players and named players
    (ids look like "id1222502"); under half named is worth reporting.
C6. `python3 models/parlay/suggest.py`, then `python3 models/promo/promo.py`.
C7. `node models/grading/snap_games.js`, then `node models/grading/snap_flags.js`.
C8. `python3 models/grading/grade.py` (last).

## D. One publish
Copy app/bet-desk.html to <scratchpad>/betdesk/index.html (never edit bet-desk.html; it already holds the 2026-10-30 Concept E redesign, never rerun app/redesign_patch.py) and every file below that changed this run into
<scratchpad>/betdesk/ at its bare name: past_props.json, nhl_props.json, nba_props.json, nfl_props.json, games_models.json, cbb_v2.json,
cfb_model.json, game_slates.json, line_tools.json, props_NFL.json, props_NBA.json, props_NHL.json, parlay_suggestions.json,
promo_picks.json, scorecard.json, player_results.json, cfb_usage.json, projections.json, cbb_game.json, nfl_game.json, nba_game.json, cfb_game.json, sims_nba.json, sims_cbb.json, sims_nfl.json, sims_cfb.json, nhl_game.json, nfl_coaches.json and cfb_v2.json (file time in the last 30 h; J 2026-11-11: tennis and soccer files are not published while those sports are off the desk),
sim.js (from app/sim.js, the Watch-the-sim viewer; always include it),
and props_vs_close.json if its "made" is newer than the published copy.
Publish with the Artifact tool: url https://claude.ai/artifact/Pdq3m2UxoriBf2gBdzgBp4, file_path <scratchpad>/betdesk/index.html,
root <scratchpad>/betdesk, files map of those names. Data files go at the ROOT path (the page fetches nhl_props.json, not data/...).
If refused for files you have not read, read them with the Artifact read action (paths) and publish again. Do not pass capabilities.

## E. Report
All fine: no reply; set_thread_resolved(resolved=true) and end with no_reply_needed.
Anything failed or tripped (a step error, a sport with games but no lines, the credit check, the name check, the publish):
post ONE short message saying exactly what (no secrets), leave the thread open, and also send it to the Bet Desk thread
(send_message to session_01JsbVsY24TteeBqiGur7frJ) so the owner can fix it.
