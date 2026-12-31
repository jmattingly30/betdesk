# J's Bet Desk

Private, standalone version of the Bet Desk (moved out of the Claude artifact on 2026-11-02).

- `public/` is the whole app: `index.html` plus the model and odds data files it loads. It's a static site with no build step.
- Bets and settings save on the device (browser storage). Use **Settings (⚙) → Backup → Export / Import bets** to back them up or move them between devices.
- Add it to an iPhone home screen from Safari: Share → Add to Home Screen.

## Model names and versions

Every model has one name: `<Sport> <job> Version <N.N>: <subtitle>`, for example "NFL game Version 2.4: drive model with ESPN outs"
(J, 2026-12-05). A whole number is a new engine or a change that moves most projections; a decimal is anything smaller,
numbered in order. Builds that never went live get the next number on their sport's line and are marked challenger.
"Model A" and "Model B" are retired: the projection is the sport's live game version, and the price check
(`models/pricing`) has its own version line.

`app/data/model_versions.json` is the one list of names, versions, subtitles, old names and code locations. Code
folders are named for their job, never a version (J 2026-12-05): `models/nfl_game`, `cbb_game`, `nba_game`, `cfb_game`,
`nhl_game`, `tennis_match`, `pricing/shared` (was `model-b`), and older models still in use `cbb_tempo` (was `cbb`),
`cfb_epa_ratings` (was `cfb-v3`), `cfb_ppa_j` (was `cfb-v2`), `nba_lineup` (was `nba-team`), `team_ratings` (was
`team-strength`). Data files follow (`app/data/nfl_game.json`, `nhl_game.json`, `projections.json` was `model_a.json`);
the old data file names keep publishing as copies until 2027-01-05. `tools/legacy_names.py` holds the old-to-new map
(older notes and the Claude project folder, now an archive, still use the old names). Any PR that changes a model updates this file in the same PR
and names the new version in its title; run `python3 tools/check_versions.py` before pushing.

The **model versions** check (`.github/workflows/versions.yml` -> `tools/check_version_bump.py`) runs on every pull
request. It fails when the PR changes model code (`.py`/`.js`/`.gs`/`.sh` under a model's `code` paths in the file;
data, history and docs never count) without updating `model_versions.json`. A PR that changes code but moves no
projection (a refactor, logging, an override list) passes with a line `Version: none - <reason>` in its description.
The PR template has the `Version:` line.

Every logged projection carries a version stamp (`"ver": "nfl_game@2.4"`, from `models/versions.py`): game runs
(`models/*_ab/history/runs.jsonl`, `models/nhl_game/history/log.jsonl`), and price check rows (`ver` = the projection or
player model behind the row, `pv` = the price check version). The Monitor grades accuracy by version; rows logged
before stamps existed are matched to the version live on their game date.

## Hosting (Cloudflare Pages, free)

1. https://dash.cloudflare.com → Workers & Pages → Create → Pages → **Connect to Git** → pick `jmattingly30/betdesk`.
2. Framework preset: **None**. Build command: *(leave empty)*. Build output directory: `public`. Deploy.
3. Keep it private: Zero Trust → Access → Applications → Add → Self-hosted, enter the `*.pages.dev` domain, and add a policy "Emails: <your email>". Cloudflare emails you a one-time code to sign in.

Every push to `main` redeploys the site.

## Shared desks (sign-in, guests, Honcho)

`wrangler.jsonc` + `worker/` put a Cloudflare Worker in front of every request:

- **Sign-in by invite link.** `/join/<token>` shows an "Open my Bet Desk" button (so link previews in message apps do not use the link up); tapping it sets a signed, HttpOnly cookie (400 days). J's link uses the
  `OWNER_TOKEN` secret; each guest's link is made in J's desk (Settings > People), works once (one device), and only its
  SHA-256 hash is stored. "New link" is for another device; "Sign out everywhere" and "Turn off" block that person.
  A shared link (`/invite/<token>`, Settings > People > "One link for several people") lets up to N people each make
  their own desk by typing a name; making a new one or "Turn off" closes it. Anyone else gets a "this desk is private" page.
- **Separate storage.** Each person's bets and settings live in their own Durable Object (`u:<id>`); the guest list is
  in `directory`. The person always comes from the cookie, never from the request, so bets cannot mix. J's desk
  (`public/index.html` + `public/account.js`) now saves to J's account and copies the bets on a phone up once.
- **What each person can load.** J: everything in `public/`, as before. Guests: only `public/guest/` (a simple pick
  sheet built by `worker/picks.js` from the `*_ab.json` files, `tennis_match.json` and `prop_picks.json`, the desk's own prop flags
  written by `models/grading/snap_flags.js` each morning and `--picks-only` on every pull), icons, and `/api/*` for their own data. Raw model files,
  J's page and J's bets are never served to guests.
- **Honcho** (`worker/honcho.js`, guests only): bets, results, passes and "tell the desk" notes are sent as the guest's
  messages; once a day (and every 6 actions) Honcho's answer sets their sport order, detail level (1 Simple,
  2 Guided, 3 Full; also grows with use) and the note at the top of their desk.

Secrets (Cloudflare > Workers & Pages > betdesk > Settings > Variables and secrets, type Secret):
`SESSION_SECRET` (any long random string), `OWNER_TOKEN` (long random string; J's link is `https://<site>/join/<OWNER_TOKEN>`),
`HONCHO_API_KEY`. Until the first two are set, the Worker serves `public/` with no sign-in, exactly as before.
If Cloudflare Access protects the site, add each guest's email to its policy, or remove the Access app (the Worker
sign-in replaces it). Local test: `npx wrangler dev --env-file <file with the three secrets>`.

## Odds pipeline (GitHub Actions)

The pull scripts and model inputs now live here (`app/`, `models/`, `op/`, `archive/`, same layout as the Claude project
folder; the runner links the repo at `/mnt/project-files/sports-analytics` so the routine steps run unchanged).
`tools/morning.sh`, `tools/pull.sh`, `tools/cfb_v2.sh` follow `app/routines/morning_chain.md` and `odds_pulls.md`,
copy changed data into `public/` and commit to `main` (which redeploys the site). A failed step fails the job, so
GitHub emails you, after whatever did refresh is published.

| workflow | Denver time |
|---|---|
| Bet Desk morning chain | daily 6:30 |
| Bet Desk noon pull | daily 12:05 |
| Bet Desk night pull | daily 22:15 |
| Bet Desk NFL Sunday injuries (ESPN outs -> NFL game score + sim, no odds keys) | Sun 9:00 |
| Bet Desk NFL Sunday pull | Sun 20:45 |
| Bet Desk NFL Tuesday pull | Tue 15:30 |
| CFB game 1.0 (J's CFB v2) weekly refresh | Mon + Thu 9:00 |
| News near start (injury rescan; re-projects NBA within 4 h of tip or NFL within 2 h of kickoff only when a status changed) | daily every 20 min at :05/:25/:45, 8:05-20:25 (not 12:05) |

Each workflow file only sets its schedule and script; the shared job is `.github/workflows/run.yml`. Before every publish
`tools/drop_crossed_games.py` takes off model rows whose game id ESPN has since given to another matchup, then
`tools/check_data.py` checks that games, teams and players line up across the data files (a crossed game fails the job).
Start times: the Cloudflare Worker cron (`worker/schedule.js`, needs the Worker secret `GH_DISPATCH_TOKEN`, a fine-grained
GitHub token with Actions read/write on this repo) starts each run on time; GitHub's own schedule is the backup, since it
fired 5-8 h late or not at all in Nov 2026. GitHub cron is UTC, so each has two crons (daylight and standard time); the
`gate` job in run.yml skips the off-by-an-hour one, a schedule the Worker already ran in the last 3 h, and one GitHub
fired more than 4 h late (8 h for the morning chain). Each has a Run workflow button on the Actions tab. Secrets (Settings > Secrets and variables > Actions):
`ODDSPAPI_API_KEY`, `ODDS_API_KEY`, `CFBD_API_KEY`.

Model code is changed only in this repo. The Claude project folder's copy is an archive and is no longer synced (2026-12-24).
