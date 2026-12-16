# Watchlist angles (J 2026-12-16)

J: "Send all the watchlist edges to the desk as things to flag. This will also require the desk to do something like a
daily news sweep for things like players/coaches leaving and weather."

The CFB + NFL postseason screen (report https://claude.ai/artifact/KSsSGxsqBg4kiKqyybEe3J, code in the project folder
`edge-analysis-2026-12/postseason/`) tested 61 ideas. None passed the 10% false-discovery cut; 19 made money in past
seasons and in the left-out-season test, so they are on the **Watchlist**. This folder shows those 19 on the desk as
**flags**: attention only. A flag never changes a label (Bet / Lean / Pass), a stake or the confidence 1-5.

| File | What it does |
|---|---|
| `angles.json` | The 19 angles: rule in plain words, market, research numbers (bets, ROI, 95% range, left-out-season ROI, CLV, bets needed to confirm), caveat. |
| `news.py` | Daily news sweep (morning, noon, night). ESPN team news for every CFB bowl / CFP team (last 45 days), ESPN league news for NFL QBs, ESPN scoreboard forecasts for NFL and bowl games. Free, no key. Writes `app/data/news_sweep.json` and appends new headlines to `history/news_log.jsonl`. |
| `flags.py` | Checks every upcoming CFB / NFL game on the price check against the 19 rules. Writes `app/data/angle_flags.json` (the simple desk reads it) and paper-tracks every flag in `history/track.json`. Runs after the price check in the morning chain, every pull and every hourly run. |
| `confirm.json` | Hand-confirmed news: a head coach who will not coach the game (`coach_left`, angle C13), a usual starting QB who will not start (`backup_qb`, angle C23). |
| `data/` | Caches: this season's conference title games (ESPN), NFL head-coach playoff games (nflverse games.csv). |

## Flag status
- **on**: the rule is met from data (schedule, lines, 247 team talent, records, forecast, projected NFL starter, the desk's own pick).
- **check**: the rule rests on a headline the news sweep found. Keyword matching is not proof: read the story.
- **confirmed**: the team is listed in `confirm.json`, or the headline says it outright ("Jake Dickert won't coach Wake Forest in CFP").

## Where each input comes from
| Angle | Input |
|---|---|
| C01ml_real, C02sp, C02ml, N19, N19all | The desk's own Bet / Lean rows in `priced_bets.json` (the research graded the desk rule, Lean or better). |
| C07, C18 | ESPN scoreboard, Dec 1-10 (conference title games and winners); C07 adds the home team's ESPN schedule. |
| C11 | `data/cfbd/cfbd_talent.csv` (247 team talent, latest season). Non-CFP bowls only. |
| C13, C23 | News sweep headlines (+ `confirm.json`). |
| N02, N05, N06, N13WC, N13SB | Playoff round (ESPN week / nflverse week 19-22) and the desk's consensus spread. |
| N09 | ESPN forecast: outdoors and 35°F or colder, one dome/warm team. |
| N11 | Head-coach playoff games from nflverse games.csv (from 1999). |
| N16 | `models/team_ratings/nfl/qb_change.json`: projected starter is a backup right after the usual starter played. |
| N17 | ESPN records: .400 or worse vs .500 or better, weeks 17-18. |

## Paper tracking (the math)
Each flag is recorded the first time it appears, at the best Colorado price **at the consensus line** (the line most
books show, so an off-market half point bought with extra juice doesn't flatter it). 1 unit per flag, like the research.
- Win pays decimal price − 1 (decimal = 1 + American/100 for plus prices, 1 + 100/|American| for minus prices); loss = −1; push = 0.
- ROI = units ÷ (wins + losses).
- CLV in points (spreads, totals) = first line − last pregame line, signed so positive means we got the better number.
  Moneyline CLV = last pregame implied chance − first implied chance.
- Results by angle and by status (on / check / confirmed) go into `angle_flags.json` → `record`, shown on each flag.

To promote an angle it still needs the research bar: profit, left-out seasons profitable, BH 10% pass and 200+ bets.
Most need several hundred more bets (`bets_to_confirm` in `angles.json`), i.e. years of postseasons.
