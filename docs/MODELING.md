# Modeling rules

J's rules for every model in this repo, with the date J set each one. Read this before you change, test or propose a model.
If a rule here and something J says now disagree, J's newest words win, and this file gets updated in the same pull request.

This repo is public. Research results, betting ideas and odds data do not belong in this file.

## 1. What we are trying to do

- **Accuracy comes first** (2026-10-29). The first goal is to project the final result of a game or a player's stat line
  accurately. Beating the market is second. A model that predicts well but shows no betting edge is not a failure.
- **Project a score or a stat, then the chance** (2026-10-10). Every model predicts a number first. The win, cover or over
  chance comes from that number and its spread of outcomes. Use several factors together, not one stat.
- **Show our own number** (2026-10-18). Game cards show our model's score, not a blend with the betting line. The price check
  (`models/pricing`) compares our number with the market. It is a separate step, not a second model (2026-11-24).

## 2. How we grade

- **Yardstick** (2026-10-31): score projections are graded against closing **team totals**, and player projections against
  closing **stat lines**. Spreads and win chances are extra information, not the main grade.
- **Same games only.** When we compare our miss with the line's miss, both must cover exactly the same games.
- **Our number, unblended**, is the one that gets graded.
- **Report accuracy before betting results**, and give the number of games beside every result.
- **MAE** (mean absolute error) is the average size of the miss. If we project 24 and the team scores 30, that miss is 6.
  Lower is better.

## 3. What a projection is allowed to know

A projection may use only what was public **before the game started**, or before the bet time when we test bets.

- Starters, goalies, quarterbacks and line-ups: use the *expected* one from before the game. The player who actually played
  is an answer we did not have. This mistake has turned up in several sports' research, so check it first.
- Ratings must stop at the day before the game. A season-long rating includes the game being tested.
- Closing lines are for grading. They are not an input to a test that claims to bet at the opening line.
- Grade only projections logged before the start time.
- Do not guess at uncertain news (2026-11-24). Confirmed outs count. "Might not play" does not.
- Check player and team names and injury facts before stating them (2026-10-18).

## 4. What a model change must pass

Set 2026-12-04, updated 2026-12-07. Do these **before** offering the change to J.

1. **Full live model.** Test inside everything that runs live, not a simplified version. Gains often vanish here.
2. **Placebo.** Shuffle the new input so it means nothing, then rerun. If the shuffled version helps as much, the gain is luck.
3. **Leave one season out.** Fit without one season, test on it, and repeat for each season. Report wins out of the number tried.
4. **Bootstrap.** Redraw the games at random many times to see how far the gain could move by luck. Redraw whole dates or
   weeks together, because games on the same night are not independent.
5. **Plain size.** State the gain in points per team score and as a percent of MAE. If it is negligible, say "negligible".

Also:

- Write the idea down, with the reason it should work, before looking at results. Count every idea tried, including failures.
- Change one thing at a time, and adjust an existing model before building a new one (2026-10-10).
- Build only on ideas with full research behind them. One-pass checks go on a list of candidates (2026-11-16).
- **When all five pass, put it live.** Keep the old version running in the background for comparison (2026-12-07).
- J approves every change to a live model, to staking and to trust settings.

## 5. Sport rules

- **MLB run efficiency is not a bug** (2026-10-16). J's chain compares the runs a team really scores with the runs its hitting
  says it should score. A line-up with a great wOBA that keeps scoring little must not be projected to score a lot. Every MLB
  run model keeps this. The main MLB model is J's original chain, with no fixes stacked on top (2026-10-19). Before calling
  any of J's formulas wrong, ask what it is meant to measure.
- **Player props** (2026-10-17): compare a player only with games of similar workload, 75% to 133% of the expected minutes,
  snaps or ice time, from up to three seasons. Under three such games, show no flag.
- **College props** (2026-10-28): Colorado books do not offer them, so the desk skips CFB and CBB props.
- **Books** (2026-11-02): count every sportsbook legal in Colorado. There is no "my books" subset.
- **Football and matchups** (2026-10-10): study scheme and personnel on both sides, and keep coordinator changes separate from
  team changes.
- **Off the desk** (2026-11-11): tennis and soccer are held. Golf and cricket were dropped.

## 6. Names and versions

"Sport job Version N.N" (2026-12-05). A whole number is a new engine or a change that moves most projections. A decimal is
anything smaller. `README.md` has the details and `app/data/model_versions.json` is the list. "Model A" and "Model B" are retired.

## 7. Where J's rules pull against each other

Until J decides, use the default.

| Question | Two rules | Default for now |
|---|---|---|
| Is a very small gain worth adding? | Model usage and matchups even if the gain is small (10-10); offer only meaningful gains (12-04) | Do not put it live. List it as a candidate with its size. |
| Can weather and other inputs be added to MLB totals? | No fixes stacked on J's chain (10-19); put tested improvements live (12-07) | Leave the live model alone and ask J. |
| Can we aim at margin against the spread? | Grade on team totals, not spreads (10-31); large favorites are a known margin problem | Team totals decide. Margin is a second check. |
| Start the next research round right away? | Always keep digging (10-27); keep usage low (11-16) | Name the next idea and wait for J's go. |
