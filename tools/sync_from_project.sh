#!/bin/bash
# Bring the repo up to date with the Claude project folder (run from a Claude session that has the folder).
# Usage: bash tools/sync_from_project.sh [PROJECT_DIR]   (default /mnt/project-files/sports-analytics)
# 1. code + model files: every file the repo already tracks under app/ models/ op/ archive/ is copied if it changed
# 2. app/data/*.json: copied when the project copy is newer than the repo's last commit of that file
#    Steps 1-2 go through tools/legacy_names.py (J 2026-12-05 folder rename): the project folder keeps the old folder and
#    file names (models/nfl_ab, app/data/nfl_ab.json, ...), so each repo file is read from its old project path and old
#    paths in the copied text are rewritten to the new names. New files are no longer picked up automatically: add them by hand.
# 3. public/index.html rebuilt from app/bet-desk.html (tools/standalone_patch.py), data copied into public/
# Then review `git status` and commit.
set -eu
P="${1:-/mnt/project-files/sports-analytics}"; R="$(cd "$(dirname "$0")/.." && pwd)"; cd "$R"
python3 tools/legacy_names.py sync "$P"
python3 tools/standalone_patch.py app/bet-desk.html public/index.html
SA="$R" bash -c 'source tools/ci.sh; publish'
echo "now: git status, then commit and push"
