#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
python_bin="${PYTHON:-.venv/bin/python}"
root=runs/purchase
mkdir -p "$root"
case "${1:-offline}" in
  build)
    for name in recall items; do
      file="$root/$name.jsonl"
      if [[ ! -s "$file" ]]; then
        curl -fLsS --retry 3 "https://huggingface.co/datasets/benchen4395/KuaiSearch/resolve/16f555af360f6a86209f60eb1f12462f9e25be2c/${name}_lite/train.jsonl" -o "$file.part"
        mv "$file.part" "$file"
      fi
    done
    "$python_bin" experiments/purchase/build.py "$root"
    ;;
  offline|live)
    "$python_bin" experiments/purchase/evaluate.py "${1:-offline}" "${2:-dev}" --segment "${3:-condition}"
    ;;
  *) echo "Usage: $0 build | {offline|live} {dev|test} [condition|other]" >&2; exit 2 ;;
esac
