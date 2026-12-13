#!/bin/sh
# One command: an empty environment from uv.lock, then a research policy on one debug seed. Not the submission demo.
#   sh scripts/check3_sample.sh [retain_v1|step_v1|s4_tuned|s5h]
set -eu
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export UV_PROJECT_ENVIRONMENT="$TMP/venv"
uv sync --frozen --no-dev --quiet
"$TMP/venv/bin/python" -m aegismm.evaluation.check3 sample --policy "${1:-retain_v1}"
