#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
py="${PYTHON:-.venv/bin/python}"
run_phase() {
    local phase="$1"
    shift
    "$py" -m "experiments.review_query.$phase" "$@"
}
case "${1:-help}" in
  prepare)
    if [[ ! -f runs/review-query/pilot/raw.json ]]; then run_phase extract; fi
    run_phase build ;;
  generate)
    run_phase generate --max-calls "${MAX_CALLS:-250}" --workers "${WORKERS:-6}"
    run_phase repair ;;
  validate) run_phase validate ;;
  audit) run_phase validate; run_phase audit ;;
  evaluate)
    uv run --no-project --with sentence-transformers==5.4.0 --with pydantic python -m experiments.review_query.benchmark
    run_phase report ;;
  phase5)
    run_phase plans
    uv run --no-project --with sentence-transformers==5.4.0 --with pydantic python -m experiments.review_query.phase5
    run_phase compare ;;
  compare) run_phase compare ;;
  oracle) run_phase oracle ;;
  router) shift; uv run --offline --no-project --with sentence-transformers==5.4.0 --with pydantic python -m experiments.review_query.router "$@" ;;
  phase8|report8)
    modules=(phase8)
    if [[ "$1" == phase8 ]]; then modules=(features8 rerank phase8); fi
    for module in "${modules[@]}"; do
      HF_HUB_OFFLINE=1 uv run --offline --no-project --with sentence-transformers==5.4.0 --with pydantic python -m "experiments.review_query.$module"
    done ;;
  prepare9) run_phase holdout; run_phase inputs9 ;;
  phase9) HF_HUB_OFFLINE=1 uv run --offline --no-project --with sentence-transformers==5.4.0 --with pydantic python -m experiments.review_query.phase9 ;;
  phase10) run_phase phase10 ;;
  all)
    for phase in prepare generate validate audit evaluate; do "$0" "$phase"; done ;;
  *) echo 'Usage: run.sh prepare|generate|validate|audit|evaluate|phase5|compare|oracle|router|phase8|report8|prepare9|phase9|phase10|all'; exit 2 ;;
esac
