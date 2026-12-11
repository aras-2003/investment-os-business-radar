#!/usr/bin/env bash
# Fast local preflight; use CI-approved tool versions and an isolated Python env.
# This is not a substitute for workflow lint, secret scan or PostgreSQL integration.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
python_bin="${PYTHON:-python3}"
ruff_bin="${RUFF:-ruff}"
"$python_bin" scripts/check_architecture.py
"$python_bin" scripts/check_quality.py
"$python_bin" scripts/check_process_contracts.py
"$python_bin" scripts/check_readability.py
"$ruff_bin" check scripts tests
"$ruff_bin" format --check --diff scripts tests
"$python_bin" scripts/check_sql.py
"$python_bin" -m scripts.check_sql_style
"$python_bin" -m scripts.check_bronze_pilot
"$python_bin" -m scripts.audit_sql_metrics
"$python_bin" -m unittest discover -s tests -v
