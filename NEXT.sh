#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$ROOT_DIR/setup"

if [[ ! -d "$PROJECT_DIR/src/setup_core" ]]; then
    printf 'ERROR: project directory is missing or invalid: %s\n' "$PROJECT_DIR" >&2
    exit 1
fi

cd -- "$PROJECT_DIR"
export PYTHONPATH="$PROJECT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

failures=0

run_check() {
    local label="$1"
    shift

    printf '\n========== %s ==========\n' "$label"
    if "$@"; then
        printf 'RESULT: PASS — %s\n' "$label"
    else
        local status=$?
        printf 'RESULT: FAIL — %s (exit %s)\n' "$label" "$status" >&2
        failures=$((failures + 1))
    fi
}

printf 'Phase-01 Python migration validation\n'
printf 'Project: setup/\n'
printf 'Scope: tests, compilation, status and dry-run only.\n'
printf 'No install, auto-install, rollback or runtime property changes will be run.\n'

run_check "Full unittest suite" python -m unittest discover -s tests -v
run_check "Python compilation" python -m compileall -q src
run_check "Phase 01 status" python src/01_session_slice.py --status
run_check "Phase 01 dry-run" python src/01_session_slice.py --dry-run
run_check "Phase 02 status (regression guard)" python src/02_session_memory_low.py --status
run_check "Phase 02 dry-run (regression guard)" python src/02_session_memory_low.py --dry-run

printf '\n========== FINAL RESULT ==========\n'
if (( failures == 0 )); then
    printf 'RESULT=PASS\n'
    exit 0
fi

printf 'RESULT=FAIL (%s check(s) failed)\n' "$failures" >&2
exit 1
