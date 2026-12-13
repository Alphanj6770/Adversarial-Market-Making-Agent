#!/bin/sh
# One command: an empty environment from uv.lock (no Torch), then one CHECK 4 policy on a debug seed with every replay check.
# Not the submission demo.   sh scripts/check4_sample.sh [H|C|A|B|M|MP]
set -eu
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export UV_PROJECT_ENVIRONMENT="$TMP/venv"
uv sync --frozen --no-dev --quiet
"$TMP/venv/bin/python" -m aegismm.evaluation.check4 sample --policy "${1:-H}"
