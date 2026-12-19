#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD:$PWD/demo"
exec .venv/bin/python demo/server.py
