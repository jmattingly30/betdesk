# NHL shot-state sim (team model)

> **Name (J 2026-12-05 naming rule, `app/data/model_versions.json`):** NHL game Version 3.1 (live, 2026-12-08): shot-state sim with rest + skater RAPM line-up layer. Version 3.0 (shot-state sim with rest, was "NHL sim") is still simulated on every run and graded in the background. 1.0 summed skaters and 2.0 Kalman rebuild (was "NHL Model A") are retired. Folder renamed 2026-12-05 from `models/nhl_sim`.

Built 2026-11-16 from the design in `docs/design/nhl-soccer-models.md`. Research: `docs/research/nhl-soccer.md` and the October sim study.

What it does: plays each game in 5-second steps. Shot and goal rates depend on the score, the skaters on the ice and an empty net; team shot volume, shot quality, special teams, penalties and finishing come from recent games (no look-ahead); the starting goalie has his own rating; overtime is 3-on-3 and a shootout is a coin flip. Output is each team's full goal distribution.

Rest is the one change from the October sim: a team on the second night of a back-to-back scores at 0.92 of its usual rate.

## Files

- `prep_events.py` play-by-play -> shots, time by game state, final scores.
- `lib.py` league base rates, team-game table, ratings, the frame the sim reads. Settings are at the top.
- `sim.py` the simulator.
- `live.py <scratch>` daily: downloads this season, rates, simulates today's and tomorrow's games, writes `app/data/nhl_game.json`, appends `history/log.jsonl`. Only games that have not started are logged.
- `grade.py <scratch>` grades the last row logged before each game started -> `history/grade.json`.
- `hist.py` rebuilds `data/hist.parquet` and `data/sums.json` (finished seasons). Run once after each season, then raise `FILE_YEAR` in `live.py`.
- `backtest.py` the rest test below.

## Version 3.1: skater-rating (RAPM) line-up layer (2026-12-08)

`rapm_layer.py` rates every skater's 5-on-5 offence and defence (expected goals per 60 with him on the ice, holding the other
skaters fixed; ridge regression, refit on the 1st of each month into `rapm/ratings.json`). Before each game it values the team's
line-up (the skaters who dressed in its last game, weighted by usual ice time) and shifts the team's projected goals by
`b_delta x (line-up change vs last 10 games) + b_level x (line-up level)`, own offence plus the opponent's defence
(`rapm/coef.json`, capped at 0.6 goals). `live.py` turns the shift into a scoring multiplier and re-runs the sim with the same
random numbers, so every number on the desk moves together. Each logged row keeps `lu` (the shifts) and `b` (3.0's numbers);
`grade.py` writes `versions` (3.1 vs 3.0 on the same games) into the grade, and the Monitor shows both in Average miss by version.

History test (2021-22 to Dec 2026, 14,082 team-games, coefficients fit leaving each season out, last-game line-up = no hindsight):
team goals miss -0.24%, game total -0.24%, margin -0.70%, better in 6 of 6 seasons; on 1,790 team-games with a closing line
3.1 missed by 1.382 vs the close 1.387 vs 3.0 1.388. Research: https://claude.ai/artifact/9McRztrkxvxkWLMpVkNcTY.
Limits: the line-up is last game's, not tonight's confirmed one (scratches and returns are missed until they play); with the
real line-up the history gain was about a third bigger. Rookies and call-ups with no NHL 5v5 time are rated 0 (average).

## Test of the rest step (`backtest.json`)

Regular seasons 2022-23 to Nov 2026, 5,578 games, ratings walk-forward. The multiplier used for each season was fitted on the other seasons.

| Team scores | n | Miss, no rest | Miss, with rest | Bias, no rest | Bias, with rest |
|---|---|---|---|---|---|
| All | 11,156 | 1.3883 | 1.3832 | +0.07 | +0.04 |
| Second night | 1,675 | 1.427 | 1.393 | +0.27 | +0.03 |
| Rested | 9,481 | 1.3815 | 1.3815 | +0.04 | +0.04 |

Better in all five seasons on second-night teams (t -6.0 overall).

## Limits

- Starting goalie is the team's most used goalie of its last ten games, not the confirmed starter.
- The line beside each game is team goals implied by the moneyline and game total (Pinnacle when listed). Our odds pulls do not carry team-total markets.
- No injury feed. Since 3.1 the line-up layer uses the skaters from each team's last game (see above), so a scratch or a return shows up one game late.

## On the Bet Desk (2026-11-17)

NHL > Games lists every game in `nhl_game.json`: the sim's score and win chance (the projection, not blended), the market's implied team goals beside it, and in the game tile the 80% ranges, overtime chance, and our chance for the moneyline, puck line, total and team totals 2.5/3.5 (from `dt`, `pl`, `dh`, `da`). Started games stay listed for 30 h with the final (`fs`). Data > the projection vs B shows the grade (`grade` in `nhl_game.json`): team goals and totals vs the market, by team, latest games. No bet engine (Model B) for NHL yet.
