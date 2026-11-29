#!/usr/bin/env bash
# The one test command: runs the offline tests, then scores the golden set. The last line printed is the score.
#   scripts/test.sh
# It needs no API key and no network: the golden set is scored with the rules, which are the part that must never be wrong.
# To score the model on the same set (needs ANTHROPIC_API_KEY, costs a few cents):  python -m triage check --mode hybrid --min-correct 8
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pytest -q
python -m triage check --mode rules
