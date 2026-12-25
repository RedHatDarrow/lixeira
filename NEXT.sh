#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT_LINK="$REPO_ROOT/PROJETO"

if [[ ! -L "$PROJECT_LINK" ]]; then
    printf "%s\n" "ERRO: PROJETO não é um symlink; handoff cancelado." >&2
    exit 1
fi

PROJECT_DIR="$(readlink -f -- "$PROJECT_LINK")"
if [[ "$PROJECT_DIR" != "$REPO_ROOT/setup" ]]; then
    printf "%s\n" "ERRO: PROJETO não resolve para setup/; handoff cancelado." >&2
    exit 1
fi

exec python3 "$PROJECT_DIR/tools/info/021_diagnosticar_psi_io_unidades_readonly.py" --duration-seconds 600 --interval-seconds 10
