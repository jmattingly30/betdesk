# Repo map (written 2026-11-13 for the deep audit; update when files move)

Read this instead of re-reading code. J's modeling rules are in `docs/MODELING.md`; short instructions for Claude are in `CLAUDE.md`.

## What the repo is
- `public/` — the site (static, Cloudflare). `index.html` is BUILT from `app/bet-desk.html` by `tools/standalone_patch.py`; the JSON beside it is copied from `app/data/` by `publish()` in `tools/ci.sh`. Never hand-edit `public/`.
- `worker/` + `wrangler.jsonc` — Cloudflare Worker in front of the site: invite sign-in (`index.js`), one Durable Object per person for bets (`desk.js`), guest pick sheet (`picks.js`), Honcho notes (`honcho.js`). `public/account.js` is the browser side.
- `app/` — the desk source and the exporters.
  - `bet-desk.html` (410 KB, inline JS; owned by the "Private betting app and tracker" thread). UI layer = `redesign.js`, inlined by `redesign_inline.py`. `sim.js` = Watch the sim viewer.
  - `op_live.py` OddsPapi sweep -> `app/data/odds/*.json`. `export_slates.py` -> `game_slates.json` (games + consensus lines, every model joins to it by game id). `line_tools.py` -> `line_tools.json` (fair price, EV, middles, arbs). `export_games.py`, `export_projections.py`, `export_nba_props.py`, `export_nfl_props.py`, `add_recent.py` (workload rule), `past_props.py`.
  - `routines/*.md` — the step lists the shell scripts mirror (Claude routines used the same lists).
- `models/` — one folder per model.
  - Live game models (projection + old price-check tiers): `cbb_game/`, `nfl_game/`, `nba_game/`, `cfb_game/` (each: `live.py` -> `app/data/<sport>_ab.json` + `history/runs.jsonl`; `grade.py` -> `history/grade.json`). `tennis_match/` is held.
  - Projection engines: `rebuild/basketball` (NBA stack, CBB v2 in `cbb_live/`), `rebuild/football` (NFL drive model, CFB v4 in `cfb_gap/live/`), `rebuild/hockey`, `rebuild/shadow/shadow.py` (live shadow projections).
  - NHL team model: `nhl_game/` (shot-state sim with rest; `live.py <scratch>` -> `app/data/nhl_game.json` + `history/log.jsonl`, `grade.py`, `hist.py` yearly, `backtest.py`). Not on the desk yet.
  - Shared price-check code (was Model B): `pricing/shared/` (`devig.py`, `ml_anchor.py`, `unproven.py`, `pregame.py` = keep started games frozen).
  - `pricing/width.py`: daily check that our margins and totals look like the market's. Shown on the Monitor page.
  - `pricing/live_gap.py`: weekly check of our live accuracy against past seasons' back-tests (`usual_gap.json`). Rebuild once a season.
  - Player props: `nba-player/`, `nfl-player/`, `nhl-player/`; `injuries/scan.py` (injury feeds + point-in-time log), `injuries/nba_report.py` (reads the NBA's official injury report PDF; ESPN is the fallback), `injuries/near.py` (which league to re-project after a rescan; `tools/news.sh`, every 20 min before games).
  - Watchlist angles (J 2026-12-16): `angles/` (`news.py` ESPN news sweep + forecasts -> `news_sweep.json`; `flags.py` -> `angle_flags.json` + paper tracking in `angles/history/track.json`). Attention only, never changes a label.
  - Team news (2026-12-31): `news/` (`collect.py` hourly ESPN headlines + roster moves -> `team_news.json`, first-seen log in `news/history/`, game pages only, never changes a projection; `nhl_out.py` takes players ESPN has Out / IR / Suspended off `nhl_props.json`; `teams.json` = ESPN ids to desk names, rebuilt by `teams.py`).
  - `grading/grade.py` (scorecard.json), `snap_games.js` / `snap_flags.js` (headless desk snapshots), `sims/build.py`, `parlay/`, `promo/`, `oddspapi/`, `team-strength/`, older `cbb/`, `cfb-v2/`, `cfb_epa_ratings/`.
- `tools/` — `ci.sh` (step/publish/commit helpers), `morning.sh`, `pull.sh noon|night|nfl`, `cfb_v2.sh`, `check_data.py` (data check before every publish), `test_day.py` (runs a pull request on a saved Saturday and on days with no games, no teams or no lines; `.github/workflows/test-day.yml`).
- `.github/workflows/` — `run.yml` is the shared job; `morning.yml`, `noon.yml`, `night.yml`, `nfl-sunday.yml`, `nfl-tuesday.yml`, `cfb-v2.yml` only set schedules. The `run` job in run.yml shares concurrency group `betdesk-data` (its `gate` job decides first, outside the group). `worker/schedule.js` (Cloudflare cron) starts them on time.
- `docs/audit/`, `docs/research/` — findings from the audit and research rounds.

## Entry points
- Morning: `tools/morning.sh` = odds sweep (background) -> props (NHL, NBA, NFL) -> team models -> slates -> line tools -> A+B live + grade per sport -> sims -> parlays/promo -> snapshots -> grade -> publish + commit to main.
- Pulls: `tools/pull.sh` = odds sweep -> injury scan -> slates -> line tools -> projection + old tiers per sport -> guest picks -> sims -> publish + commit.

## Rules that bite
- Scheduled runs rewrite `app/data/**`, `public/*.json`, `models/**/history/*`, `models/**/data/**` on main. Never put those files in a pull request (it will conflict).
- Applied one-shot patches live in `archive/applied-patches/`; never rerun them.
- This repo is the only home for its code. The project folder (`/mnt/project-files/sports-analytics`) holds an older copy as an archive.

## Known issues
See `docs/audit/betdesk.md`.
