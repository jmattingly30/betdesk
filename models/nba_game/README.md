# NBA projection + price check (J 2026-11-05 rollout; third sport on the projection + tiers system after CBB and NFL)

> **Name (J 2026-12-05 naming rule, `app/data/model_versions.json`):** NBA game Version 2.4 (live): 2.3 + past closing totals and rest on the total. 2.3 = rebuild stack with injury scan + RAPM line-up layer (2.2 = without the layer). 2.0 = rebuild stack, 2.1 = component fix and sim ranges (was "NBA Model A"); 3.0 = possession sim (challenger). The A/B/C tiers below are Price check 2.0/2.1 (retired: the desk prices through `models/pricing`, Price check 3.2). Folder renamed 2026-12-05 from `models/nba_ab`.
**Version 2.4 (2026-12-30): past closing totals and rest** (`market_memory.py`, weights in `market_memory.json`). Moves the total only,
half to each team. Uses closing totals of past games, never tonight's. 2.3 keeps being graded in the background on the Monitor page.

**Version 2.3 (2026-12-07, J "Build the rapm layer"): RAPM line-up layer** (`rapm_layer.py`, data in `rapm/`). After the
component fix, each team's score moves by `k1 (dO_own) + k2 (LO_own) + k3 (dD_opp) + k4 (LD_opp)` (centred, clipped to +-4):
LO/LD = tonight's expected players' offense/defense RAPM (points per 100 possessions, ridge pulled toward a box-score prior,
refit on the 1st of each month from ESPN play-by-play stints, 3 seasons back, half-life 1 season, lambda 1500), weighted
by recent minutes; dO/dD = that minus the team's last 10 line-ups at tonight's ratings. Expected players = available in
one of the team's last two games, minus injury-scan outs (p <= 0.25) and players no longer on the team (same rule as the
history fit: no hindsight). k = 0.35 / 0.09 / 0.43 / 0.09 (`rapm/coef.json`). Tests (stack residual, 2017-18..2025-26):
team MAE -0.39% LOSO (8 of 9 seasons), walk-forward -0.44% (7 of 7), margin -0.58%, total -0.29%, placebo +0.008%;
2026-27 desk out of sample (215 games) -0.77% (CI touches 0). The close prices ~70% of it: an accuracy gain, not a bet.
Research + stress tests: https://claude.ai/artifact/NXRckEKxXmhWGspMvMbwuE, scripts /mnt/project-files/edges-research/nba/.
Morning step B8a runs `rapm_layer.py refit` (no-op except the 1st of the month); live.py runs without the layer if the
ratings or coefficients are missing. `rapm/stints_YYYY.parquet` = last 3 seasons' stints (rebuild any season with
`rapm_layer.py stints YYYY <pbp parquet>`; refit k's with `rapm_layer.py fit-coef <stack parquet> <monthly ratings parquet>`).

Pattern copied from models/cbb_game and models/nfl_game. The projection = projected numbers, graded on J's yardstick (closing team totals +
player prop closes). The old price-check tiers = bets built on the projection (edge, confidence tier A bet / B lean / C pass).

- comp_test.py -> comp_test.json: research fix from model-b-confidence nba.json (our 3P% t -3.7 and FT rate t -2.6 overweighted,
  OREB / 3PA share underpriced). Walk-forward correction of each team's points from its predicted components x pace.
- projection_test.py -> projection_test.json: yardstick. Team MAE vs actual 2019-26: base 9.228, with fix 9.208 (7 of 8 seasons better),
  implied closing team totals 8.962. 2026 DK opener implied team totals 9.196: base 9.284, fix 9.253 (A closer 50.6%).
  Game totals 14.83 -> 14.79 (close 14.34). Sim (lib.py) 80% coverage team .79, total .80, margin .78; OT 5.1%. 'final' = live fix.
- tiers_test.py -> tiers_test.json: opener tiers out of sample. Needs /tmp/f_nba_open_sbr.parquet (run
  research/model-b-confidence-2026-11/nba.py first). Spreads, tier A = confidence top 10% same side, not early season:
  SBR 2021-22 56.9% (255, CLV +1.0), 2026 DK opener 61.9% (42, CLV +1.6); tier B (gap 3+) 48-52%; C 48-52%.
  Raw gap 5+ alone: 61% SBR but 53% DK 2026 -> not used for A. Early season (either team <= 5 games) gap 3+ 46% -> A waits.
  Totals at the opener: gap 4+ 56.1% (808, SBR 21-22), 63.2% (310, DK 2026; frame without lineup 62%, so not lineup hindsight).
  A slate-median guard made openers worse -> only used when the whole slate sits 3+ pts off (preseason level problem).
  NOTE: OddsPapi 'close' totals for NBA 2026 miss actual by 16.1 vs open 14.9 (close snapshot looks contaminated), so CLV
  there is unreliable; win rates are vs the opener.
- live.py -> app/data/nba_game.json (+ history/runs.jsonl). Run after shadow.py nba (refreshes teamgames) and export_slates.py.
  Needs rebuild/basketball/live_future_nba.py returning components (tuple items 4-6, added 2026-11-05).
- grade.py -> history/grade.json: the projection (and base) vs actual and vs implied team totals; old price-check tiers (was Model B; first time seen).
NET NEGATIVES / NOT USED: slate total guard on normal slates (worse on both openers); raw gap 5+ as tier A (did not hold on 2026
DK); close-like lines (b .04 spreads, -.06 totals: every gap size lost) -> tier C; moneyline untested -> lean max.
NOT BUILT (data not live): player-level lineup+defender possession layer (research +0.06 APE, needs tracking matchups each game);
steady-minutes prop feature (needs minutes CV in nba_props.json export).
