# betdesk

J's Bet Desk: sports projections, a price check against the market, and the site that shows them. Python and Node scripts run on
GitHub Actions, and Cloudflare serves `public/`.

Read first, when it applies:
- `docs/MODELING.md`: before any change, test or opinion about a model. These are J's rules.
- `REPO_MAP.md`: where things are. Use it before searching.
- `README.md`: versions, hosting and the job schedule.
- The `verify` skill: before you say a change to a projection, price or data script works.

## Working with J
- J is learning to code. Explain technical steps and math plainly, and define every symbol.
- Point out flaws first. No praise. Say when you are unsure.

## Do not
- **Do not put generated data in a pull request.** Jobs rewrite `app/data/**`, `public/*.json`, `models/**/history/**` and
  `models/**/data/**` on `main` all day, so it will conflict. `app/data/model_versions.json` is the exception.
- **Do not edit built files in `public/`:** `index.html` (from `app/bet-desk.html`), `today.html` (from `app/front.html`),
  `monitor.html` and `sim.js` (from `app/`), and `*.json` (from `app/data/`). The rest is edited there directly: `account.js`,
  `guest/`, `_headers` and the manifests.
- **Do not run `tools/sync_from_project.sh`.** It copies older files over this repo and undoes fixes made only here.
- **Do not rerun** anything in `archive/applied-patches/`.
- **Do not commit** secrets, J's bets, private odds history or research results. This repo is public.
- **Do not call paid or limited odds APIs** to test something. Use the odds saved in `app/data/odds`.

## Traps
- In a Claude cloud session, `/mnt/project-files/sports-analytics` is an **old copy** of this code with old folder names. On GitHub
  the same path points to this repo. Scripts with that path written in them (`grep -rn "/mnt/project-files" models`) can read old
  data or fail when run from a session.
- Running a `live.py` changes data files and adds rows to the history. Run it in a throwaway copy, as the `verify` skill shows.
- `tools/ci.sh` pushes straight to `main` as `betdesk-bot`. A rule that blocks pushes to `main` would stop every data job.
- Days with no games, undecided teams and season breaks have broken jobs before. Handle an empty slate.

## Checks
```
pip install -r requirements.txt
python3 tools/check_versions.py                                   # model names and versions
python3 tools/check_data.py                                       # games, teams and players line up; warnings are fine
cd models/mlb/app && node test/tests.js && node test/run_gas_test.js   # MLB; the only model with unit tests
```

## Pull requests
- Work on a branch and open a pull request. J decides what merges.
- A change to a model's code needs a new version in `app/data/model_versions.json`, or the line `Version: none - <reason>` in the
  pull request description. A check enforces this.
- Under "Checks", list what you ran and what it printed. Say what you did not test.
- When J corrects something that will come up again, add it here or to `docs/MODELING.md` in the same pull request.
