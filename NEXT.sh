#!/usr/bin/env bash
set -Eeuo pipefail

# Entry point for the sanitized, read-only phase-05 host validation.

ROOT="$(cd -- "$(dirname -- "$0")" && pwd -P)"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute este coletor como usuário normal, sem sudo."
    exit 2
fi

COLLECTOR="$ROOT/setup/tools/info/007_validar_fase05_readonly.py"
if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
    printf '%s\n' "ERRO: coletor da fase 05 ausente ou inseguro."
    exit 1
fi

exec python3 "$COLLECTOR"
