#!/bin/bash
# True closing lines (J 2026-12-04): OddsPapi's free price history for games that finished, read at kickoff, for grading.
# Runs at 4:30 am Denver (worker/schedule.js), before the morning chain grades; no billed OddsPapi requests, no Odds API.
source "$(dirname "$0")/ci.sh"; setup_paths
step "true closing lines (OddsPapi free history)" python3 models/pricing/closes.py
commit "closing lines" || echo "commit" >> "$FAILS"; finish
