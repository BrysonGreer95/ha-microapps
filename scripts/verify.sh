#!/usr/bin/env bash
# Same checks as CI's verify job.
set -euo pipefail
cd "$(dirname "$0")/.."
ruff check .
ruff format --check .
python -m pytest -q
node --test sdk-tests/*.test.mjs
