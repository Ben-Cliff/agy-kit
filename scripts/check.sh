#!/usr/bin/env bash
set -euo pipefail

python3 -m unittest discover -s tests
ruff check scripts tests
