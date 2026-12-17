#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
python_bin="${PYTHON:-.venv/bin/python}"
if [[ ! -x "$python_bin" && -z "${PYTHON:-}" ]]; then python_bin=python3; fi
dir=experiments/evidence_retrieval/earbuds_v1
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
if [[ ! -f runs/earbuds/corpus/reviews.jsonl || ! -f runs/earbuds/corpus/listings.jsonl ]]; then
  raw="${EARBUDS_RAW:-runs/local-archive/intentrag_legacy/runs/raw}"
  if [[ ! -f "$raw/meta.jsonl" || ! -f "$raw/reviews.jsonl" ]]; then
    echo "Set EARBUDS_RAW to the directory containing meta.jsonl and reviews.jsonl (see $dir/README.md)" >&2
    exit 1
  fi
  "$python_bin" "$dir/extract.py" "$raw"
  "$python_bin" "$dir/build.py" --corpus-only
fi
exec "$python_bin" "$dir/with_env.py" "$@"
