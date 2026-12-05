# TD vs field goal scoring mix: NFL and CFB score projections (research, 2026-12-03)

> **Names (J 2026-12-05 naming rule):** this is a dated record, so it keeps the names used at the time. Today's names: "Model A" = the projection, now **NFL game 2.4, CFB game 3.2, CBB game 2.4, NBA game 2.2, NHL game 3.0, MLB game 3.1** (tennis match 1.1 held); "Model B" / tiers A-B-C = **Price check 2.0-2.1** (retired; live = Price check 3.2); "CBB v2" = CBB game 2.0, "CFB v3" = CFB game 2.0-2.2, "v4" = CFB game 3.0, "J's CFB v2" = CFB game 1.0, MLB "v3/v3d/v3f" = MLB game 2.1/2.3/2.4, "eff" = MLB game 3.0-3.1. Full map with every version: `app/data/model_versions.json`.

J's ask (2026-12-03): research whether modeling how often each team kicks field goals vs scores touchdowns when it scores,
and the common score values that follow, can improve NFL and college football final score projections. Accuracy first:
graded against actual scores and closing team totals, not spreads or win %. Research only; nothing live changed.

Code and result files: project folder `sports-analytics/research/td-fg-mix-2026-12/` (prep, stability, point, nfl_dist,
nfl_era, nfl_spread, cfb_dist + their .json). Data: nflverse drives 2006-26 (`models/rebuild/football/data/drives_nfl.parquet`),
ESPN CFB drives 2014-26 (`research/cfb-sim-2026-10/data/drives.parquet`). Model A means: NFL `stack_nfl.parquet`
(rebuild drive model), CFB v4 (`models/cfb_game/lib.py`). Closing team totals = total/spread split.

## Short answer

1. **The trait is partly real on offense, mostly noise on NFL defense.** About 40% (NFL) to 50% (CFB) of the spread in a team
   offense's TD share of scoring drives is real; it needs roughly 100 NFL / 55 CFB scoring chances (1.5 / 1 seasons) before
   it counts as much as the league average. One real standard deviation is worth about 0.8 (NFL) to 1.1 (CFB) points a game.
2. **It does not improve the point estimate.** Feeding a shrunk, walk-forward team finishing rate into the team-score
   projection changed team MAE by 0.000 to 0.004 points (NFL better in only 3 of 9 seasons; CFB slightly worse). Points per drive
   already carries it, as J expected.
3. **Team TD/FG mix inside the sim does not improve the score shape either.** NFL: no change (within noise). CFB: slightly worse
   on exact team scores and on over/under the closing team total. A stronger tilt was clearly worse in both sports.
4. **Snapping to realistic score values does not help the point estimate.** Median, mode and snapped-to-common-score all
   have higher MAE than the plain mean in both sports. Realistic scores belong in the distribution and the display (the
   desk's "likely final" already does this), not in the graded number.
5. **One thing did work (new): the NFL sim's league-wide TD/FG mix is out of date.** Its drive tables are fit on 2008-18.
   Made field goals per drive rose from about .14 to .16 (2022-26) and the TD share of scores fell. Refitting the tables on
   the previous 5 seasons each year improved the exact team-score log loss by 0.019 (± 0.004, 7 of 8 test seasons, the 8th a
   tie) and margin log loss by 0.020, with no change on the team-total over/under Brier. It is a shape fix, not a mean fix.

## 1. Is TD vs FG finishing a stable team trait?

Per team-season (NFL 12+ games, CFB 9+, regular season, regulation). `td_share` = TD / (TD + made FG);
`finish` = TD / (TD + FG try), so a missed FG counts as a chance that did not finish. Signal share = (observed variance -
binomial noise) / observed variance. Shrink k = chances at which the team's own rate and the league rate weigh the same.

| | split-half (SB) | year to year r | signal share | true SD | shrink k (chances) | chances / season | 1 SD in pts/game |
|---|---|---|---|---|---|---|---|
| NFL offense finish | .44 | .24 | .41 | .050 | 98 | 69 | 0.85 |
| NFL defense finish | .14 | .16 | .17 | .027 | 345 | 69 | 0.45 |
| CFB offense finish | .47 | .24 | .51 | .062 | 54 | 58 | 1.22 |
| CFB defense finish | .37 | .27 | .44 | .057 | 67 | 55 | 1.05 |
| *for comparison:* NFL off chances/drive | .72 | .44 | | | | | |
| *for comparison:* NFL off points/drive | .78 | .46 | | | | | |

- Finishing repeats about half as well as getting into scoring range or points per drive. That is why points per drive
  already holds most of the usable part.
- Coach: NFL offense finish year to year r is .26 with the same head coach (466 team-seasons) and .12 with a new one (142).
  So part of it is coach/scheme; with 142 new-coach seasons the gap is suggestive, not proven. Kickers were not split out
  (a missed FG is in the finish rate, so kicker range is partly inside it).
- NFL defense finishing (red-zone defense, in effect) is mostly noise: k = 345 chances is about five seasons.

## 2. Does it change the point estimate? (no)

Walk-forward features per game: this season's earlier games + half of last season, shrunk with k above. `F_shrunk` = offense
finish + opponent defense finish vs league, x expected chances x 4 points. `F_luck` = raw minus shrunk finish (the part a
points-based rating takes at face value). Residual (actual - Model A mean) regressed on them; the bias-only row gets the same
intercept refit so the comparison is fair.

| Team MAE | NFL 2018-26 (fit 2008-17), 4,466 team scores | CFB 2022-25 leave-one-season-out, 6,764 |
|---|---|---|
| Model A | 7.384 | 8.867 |
| Model A + bias | 7.380 | 8.868 |
| + F_shrunk | 7.380 | 8.872 |
| + F_luck | 7.378 | 8.870 |
| + both | 7.381 | 8.874 |
| closing team total | 7.262 | 8.675 |

The only consistent sign: in CFB the F_luck coefficient is negative in all four seasons (-0.11 to -0.15), so Model A takes
lucky finishing slightly at face value, but the size is too small to move MAE. NFL coefficients flip sign by season.

## 3. Team TD/FG mix inside the sim (no)

Sims held at the Model A mean for every game (re-solved after the tilt), so only the shape can change. Team tilt: TD odds x
exp(phi), FG odds x exp(-phi), phi from the shrunk to-date finish on the logit scale (c = 1 = as measured, c = 2 = doubled).
NFL also tested the CFB-style strength split (FG odds move with 0.6 x strength). 2,233 NFL games 2018-26 at 3,000 sims;
3,514 CFB games 2022-25 at 1,200 sims. Differences vs the live sim, ± standard error; lower is better.

| | exact team-score log loss | team-total over Brier (vs close) |
|---|---|---|
| NFL strength split 0.6 | -0.0005 ± .0035 | -0.0004 ± .0003 |
| NFL team mix c=1 | -0.0010 ± .0040 | +0.0004 ± .0004 |
| NFL team mix c=2 | +0.0296 ± .0061 | +0.0001 ± .0004 |
| CFB team mix c=1 | +0.0085 ± .0047 | +0.0009 ± .0003 |
| CFB team mix c=2 | +0.0540 ± .0065 | +0.0020 ± .0006 |

Fails: with only 1-1.5 seasons of chances behind each team's rate, the tilt adds more noise than shape.

## 4. Realistic score values for the point estimate (no)

From the live sim's team-score distribution:

| Team MAE | NFL 2018-26 | CFB 2022-25 |
|---|---|---|
| Model A mean | 7.384 | 8.883 |
| sim median | 7.391 | 8.891 |
| mean snapped to nearest of the 15 most common scores | 7.392 | 8.945 |
| sim mode (most likely single score) | 7.855 | 9.687 |
| closing team total | 7.262 | 8.685 |

The median sits about 0.5 below the mean (team scores skew right) and still loses. Keep grading the unrounded mean;
the "likely final" stays display only (matches the 2026-11-15 finding).

## 5. League TD/FG drift in the NFL sim (works, shape only)

Live NFL sim tables: 2008-18 drives (`sim.tables()`). For each test season Y (2019-26) the tables were refit on Y-W..Y-1.

| 2019-26, 2,233 games, 3,000 sims | team-score log loss | margin log loss | team-total Brier |
|---|---|---|---|
| live 2008-18 tables | 3.5012 | 3.9156 | .2542 |
| trailing 3 seasons | 3.4845 (-0.017 ± .004) | 3.9069 | .2550 (+0.0008 ± .0004) |
| trailing 5 seasons | 3.4823 (-0.019 ± .004) | 3.8955 | .2544 (+0.0003 ± .0004) |

By season (trailing 5 minus live): 2019 -.006, 2020 -.011, 2021 -.025, 2022 -.035, 2023 -.020, 2024 -.016, 2025 -.026,
2026 +.001. The game-form shock (th_sd 0.3) was re-checked on the trailing-5 tables: 0.2 and 0.1 were no better (0.1 worse
on team-total Brier), so the live setting stays.

What is still off: even with trailing-5 tables the sim makes too many team scores of 7 (2.5% vs 1.8% real) and 14 (3.4% vs
2.7%) and too few of 20 (6.1% vs 7.1%) and 16 (3.6% vs 4.0%). CFB shows the same pattern (too many 21/28/35, too few
20/27/34): the sims under-make "touchdowns plus two field goals" games. Cause not found: real FG counts per team-game are not
more clustered than independent drives would give (NFL dispersion 1.00, CFB 0.90).

## Proposal (needs J's go)

- **Refit the NFL drive sim tables on the previous 5 seasons, once a year** (`models/rebuild/football/sim.py` `tables(lo, hi)`;
  today 2008-18 -> 2021-25). Gain: exact team-score log loss -0.019, margin log loss -0.020, team-total Brier unchanged.
  Where it shows today: the Watch-the-sim viewer (`models/sims/build.py`) and any future use of the sim for ranges. It does
  not move Model A means or the graded numbers.
- **Not proposed:** team TD/FG finishing as a model input (point estimate or sim), median or snapped point estimates.

## Research candidates (one-pass or untested; not a basis for a build)

- The desk's NFL ranges and likely final use key-number weights fit 2010-17 and score frequencies from 2008-18
  (`models/nfl_game/projection_test.json`, `score_freq.json`). The same FG drift likely makes them stale; a trailing-window refit
  check is cheap.
- The "TD + two FGs" shortfall in both sims (section 5).
- NFL coach continuity in finishing (.26 vs .12) as a prior for new-coach seasons; needs more than 142 new-coach seasons or a
  play-caller split to test properly.

## 6. Follow-up (J 2026-12-03): desk key-number weights and score frequencies

J picked "refit the sim and also check the desk's key-number weights". `keynum_era.py`, walk-forward 2019-26 (2,066 games,
`stack_nfl` means): each test season refit on the previous 5 or 8 seasons vs the live fits (margin/total weights 2010-17,
`score_freq.json` 2008-18). Differences vs live, ± standard error; lower is better.

| | margin log loss | total log loss | likely final exact |
|---|---|---|---|
| live fits | 3.8606 | 3.9855 | 1.02% |
| trailing 5 | +0.0054 ± .0061 | +0.0080 ± .0057 | 1.21% |
| trailing 8 | -0.0025 ± .0042 | -0.0007 ± .0041 | 1.16% |

- **The desk's margin and total key-number weights are not stale.** Recent-window refits are no better (trailing 5 slightly
  worse). The FG drift shows up in team-score shape, not in margins of 3/7 or in game totals (predicted margin of 3: 14.4%,
  actual 2019-26 14.7%). Leave them.
- **Likely final:** 21 -> 25 exact finals out of 2,066 games with trailing-5 frequencies. Too few to call; display only, leave it.
- **Team-score key numbers (new check):** the desk's team ranges are a plain normal curve. A normal x team-score key-number
  pmf (same method as the margin weights) cuts exact team-score log loss from 3.634 to 3.467 (-0.167 ± .009) but leaves the
  over/under the closing team total unchanged (+0.0003 ± .0004). It is also better than the drive sim on exact team scores
  (3.467 vs 3.482). The 10th-90th ranges barely move, and the likely final already multiplies in team-score frequencies, so
  there is nothing on the desk for it to change today. Research candidate only.

## Change made (J's go, 2026-12-03)

`models/rebuild/football/sim.py` `tables()` now defaults to the latest 5 complete regular seasons (`window()`: the season in
progress is left out until it has all its games; today 2021-25). It moves forward by itself once the drives file holds a full
new season. The old fit is still `tables(2008, 2018)`. Users: the Watch-the-sim viewer (`models/sims/build.py` via `trace.py`),
checked: 14 games built, every replay matches Model A. Model A means, desk ranges and grading are unchanged.
