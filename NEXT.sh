#!/usr/bin/env bash
set -Eeuo pipefail
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$ROOT_DIR/setup"
COLLECTOR="$PROJECT_DIR/tools/info/003_validar_fase01_session_slice.py"
if [[ ! -d "$PROJECT_DIR/src/setup_core" ]]; then
    printf 'ERROR: project directory is missing or invalid: %s\n' "$PROJECT_DIR" >&2
    exit 1
fi
if [[ ! -f "$COLLECTOR" ]]; then
    printf 'ERROR: sanitized information collector is missing: %s\n' "$COLLECTOR" >&2
    exit 1
fi
cd -- "$PROJECT_DIR"
exec python3 "$COLLECTOR"
