#!/usr/bin/env bash
# Fails if any GRID data (or a derived data file) is tracked or staged.
# Run before every commit and before submitting. Also checks git history.
set -euo pipefail
pattern='\.(zst|jsonl|parquet|sqlite3?|duckdb)$|stl-hackathon-2026-grid-starter'

bad=$(git ls-files | grep -Ei "$pattern" || true)
staged=$(git diff --cached --name-only | grep -Ei "$pattern" || true)
history=$(git log --all --name-only --pretty=format: | grep -Ei "$pattern" | sort -u || true)

fail=0
if [ -n "$bad" ];     then echo "TRACKED data files:";  echo "$bad";     fail=1; fi
if [ -n "$staged" ];  then echo "STAGED data files:";   echo "$staged";  fail=1; fi
if [ -n "$history" ]; then echo "In git HISTORY:";      echo "$history"; fail=1; fi
if [ "$fail" -ne 0 ]; then echo "FAIL: data must never be committed."; exit 1; fi
echo "OK: no GRID data tracked, staged, or in history."
