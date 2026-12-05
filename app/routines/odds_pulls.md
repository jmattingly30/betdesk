# Bet Desk odds pulls (J 2026-10-28 schedule; J 2026-10-29: fresh short sessions on a smaller model, each pull publishes itself,

> **2026-11-20 FEED SPLIT (J).** OddsPapi's free plan stopped pricing upcoming games (`/historical-odds` 403 RESTRICTED_ACCESS).
> Props: `python3 op_live.py --live <sports>` = OddsPapi live endpoint, Pinnacle + DraftKings (most distinct props), 2 billed
> requests per pull, paced to the 250/month limit. Game lines: The Odds API (10 books incl. Pinnacle, 3 credits per sport):
> morning `ODDS_FORCE=1 python3 export_slates.py` (all 5 sports incl. NHL -> data/odds/NHL.json), NFL pulls `ODDS_FORCE=NFL`,
> noon/night `env -u ODDS_API_KEY` (reuse the morning lines). The steps below that run op_live.py without `--live` are out of date;
> GitHub's tools/morning.sh and tools/pull.sh are the source of truth.
# noon and night pulls skip book group 4). Times America/Denver. The scheduled tasks only say "follow this file";
# change the steps here, not in the tasks.

| task | when | sports | books |
|---|---|---|---|
| Morning chain | 6:30 daily | all, plus NFL props build and the props refresh | all 12. Steps in morning_chain.md |
| Noon pull | 12:00 daily | NFL NBA NHL from OddsPapi; CFB+CBB game lines from The Odds API (3 credits each, CBB from 2026-11-02) | OP_GROUPS=3 |
| Night pull (look ahead) | 22:15 daily | all | OP_GROUPS=3 |
| NFL Sunday night pull | 20:45 Sun | NFL | all 12 |
| NFL Tuesday pull | 15:30 Tue | NFL | all 12 |

OP_GROUPS=3 skips Bally, Circa and BetOnline; op_live.py carries those books' last prices forward from the previous file.

## Steps for every pull except the morning chain (TASK names the row)
Rules: run each step in its own Bash call starting with `cd /mnt/project-files/sports-analytics/app` (never chain later steps
after a cd). Never print or store API keys. Edit no file except what the scripts write; start no other work.
1. Setup if missing: `python3 -m pip install -q pyarrow pandas numpy requests`.
2. Sweep with run_in_background and wait for it to exit (never poll with sleep):
   - Noon: `OP_GROUPS=3 python3 op_live.py NFL NBA NHL`
   - Night: `OP_GROUPS=3 OP_DEADLINE_MIN=110 python3 op_live.py NFL NBA CBB NHL CFB` (timeout 7200000; ~85 min with CBB in season; CFB last and the deadline
     stops it before the 2-hour kill, 2026-11-07)
   - NFL Sunday / Tuesday: `python3 op_live.py NFL`
   It holds data/odds/oddspapi.lock while running (one loop per key).
2b. HELD (J 2026-11-11): no tennis sweep; tennis is off the desk because its pulls kept failing.
3. Slates:
   - Noon: `ODDS_FORCE=CFB,CBB python3 export_slates.py` (college game lines from The Odds API; CBB skipped before 2026-11-02)
   - All others: `env -u ODDS_API_KEY python3 export_slates.py` (no Odds API credits; reuses saved replies)
4. `python3 line_tools.py`
4b. Noon and night: `python3 /mnt/project-files/sports-analytics/models/cbb_game/live.py` (CBB price check (old tiers) re-run on the new lines -> app/data/cbb_game.json).
4c. Every pull (noon, night, NFL Sunday, NFL Tuesday): `python3 /mnt/project-files/sports-analytics/models/nfl_game/live.py` (NFL price check (old tiers) re-run on the new lines -> app/data/nfl_game.json; J 2026-11-05).
4d. Noon and night: `python3 /mnt/project-files/sports-analytics/models/nba_game/live.py` (NBA price check (old tiers) re-run on the new lines -> app/data/nba_game.json; J 2026-11-05; ~1 min, needs scipy. The night pull catches NBA openers, where Model B's tiers were tested).
4d2. Noon and night: `python3 /mnt/project-files/sports-analytics/models/nhl_game/live.py <scratchpad>` (NHL sim re-logged beside the new lines, so the last row before puck drop is the one graded; about 30 s; needs scipy) -> app/data/nhl_game.json, on the desk's NHL Games tab.
4e. Noon and night, after step 3 (and 4a at night): `python3 /mnt/project-files/sports-analytics/models/cfb_game/live.py` (CFB price check (old tiers) re-run on the new lines -> app/data/cfb_game.json; J 2026-11-05; ~15 s).
4f. HELD (J 2026-11-11): tennis projection + price check (models/tennis_match/live.py, grade.py) does not run while tennis is off the desk.
4g. Every pull, after 4b-4e: `python3 /mnt/project-files/sports-analytics/models/sims/build.py` (Watch the sim, J 2026-11-06; NFL Sunday/Tuesday pulls: add ` NFL`; about 1 min) -> app/data/sims_{nba,cbb,nfl,cfb,tennis}.json.
4a. Night pull only: `cd /mnt/project-files/sports-analytics/models/oddspapi && python3 cfb_usage.py` (rebuilds app/data/cfb_usage.json from the CFB props; noon has no CFB props).
5. Publish (never edit bet-desk.html): copy app/bet-desk.html to <scratchpad>/betdesk/index.html, and app/data/game_slates.json,
   app/data/line_tools.json, app/data/cbb_game.json (noon and night), app/data/nfl_game.json (every pull), app/data/nba_game.json (noon and night), app/data/cfb_game.json (noon and night), app/data/cfb_usage.json (night only), app/data/sims_*.json that 4g rewrote this pull, app/data/nhl_game.json (noon and night), app/sim.js as sim.js, and each app/data/odds/props_{NFL,NBA,NHL}.json made in the last 30 hours (its "made" field) to
   <scratchpad>/betdesk/ at the bare name. Publish with the Artifact tool: url https://claude.ai/artifact/Pdq3m2UxoriBf2gBdzgBp4,
   file_path <scratchpad>/betdesk/index.html, root <scratchpad>/betdesk, files map of only those data files. If refused for files you
   have not read, read them with the Artifact read action (paths) and publish again. Do not pass capabilities.
6. All fine: no reply; set_thread_resolved(resolved=true) and end with no_reply_needed. If op_live.py fails or writes no games for a
   sport that has games, or a script or the publish fails: post ONE short message saying exactly what failed (no secrets), leave the
   thread open, and send the same line to the Bet Desk thread (send_message to session_01JsbVsY24TteeBqiGur7frJ).
