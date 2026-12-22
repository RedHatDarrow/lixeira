#!/usr/bin/env bash
set -Eeuo pipefail

# Entry point for sanitized, read-only phase-07 diagnostics.
ROOT="$(cd -- "$(dirname -- "$0")" && pwd -P)"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute este coletor como usuário normal, sem sudo."
    exit 2
fi

COLLECTOR="$ROOT/setup/tools/info/009_auditar_fase07_readonly.py"
if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
    printf '%s\n' "ERRO: coletor de diagnóstico da fase 07 ausente ou inseguro."
    exit 1
fi

exec python3 "$COLLECTOR"
