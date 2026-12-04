# APV stats site

A Baseball Savant-style site for APV, the adjusted play value stat. There are two sites, NFL and college; this first build covers the NFL.

## Layout
- `build/build_nfl.py` reads the APV engine outputs and nflverse play-by-play. It writes `site/data/nfl/`, which is git-ignored and never committed:
  - `index.json`: player search
  - `leaders/{season}.json`: leaderboards
  - `p/{pid}.json`: one file per player, with season rows, percentiles and play maps
- `site/` is a static site in plain HTML, CSS and JS modules, with no build step.
  - `index.html`: leaderboards
  - `player.html?id=<gsis id>`: player page
  - `formulas.html`: the formula reference
  - `js/field.js` draws the play map, a football field with every play drawn as a line. Glows show league percentiles by area, and big plays are gold.

## Run it locally
```
APV_DIR=/mnt/project-files/apv PBP_DIR=/tmp/apv/nfl python3 stats/build/build_nfl.py   # about 80 s
python3 -m http.server 8765 -d stats/site                                                 # open localhost:8765
```
Any missing play-by-play season is downloaded from the nflverse release.

## Rules (J, 2026-12-04)
- Every shaded number is a league percentile within the same position and season, against the qualified pool. The minimums are QB 150 plays, RB 60, WR 40 (30 in a partial season), TE 20, and defense 7 games.
- The plain APV+, APAR and APV Total are the versions with the offensive line's share removed. The versions with it left in are labelled "Line dependent". Defense has no split.
- Every page ends with the glossary (`js/glossary.js`) and links to the formulas page (`js/formulas.js`).
- College pages have no play maps until tracking data is sorted out (SkillCorner).
- Check every page at 390 px wide as well as on desktop.

## Not built yet
Player Splits and Game log tabs, team pages, defense play maps, the compare tool, the college site, deployment, and a scheduled data refresh.
