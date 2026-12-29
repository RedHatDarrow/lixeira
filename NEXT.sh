#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ ! -L "$ROOT/PROJETO" || ! -d "$ROOT/setup" || -L "$ROOT/setup" ]]; then
    printf '%s\n' "ERRO: estrutura raiz PROJETO/setup inválida." >&2
    exit 1
fi
command -v realpath >/dev/null 2>&1 || { printf '%s\n' "ERRO: realpath não está disponível." >&2; exit 1; }
PROJECT_REAL="$(realpath -e -- "$ROOT/PROJETO")"
SETUP_REAL="$(realpath -e -- "$ROOT/setup")"
if [[ "$PROJECT_REAL" != "$SETUP_REAL" ]]; then
    printf '%s\n' "ERRO: PROJETO não aponta para setup/." >&2
    exit 1
fi
COLLECTOR="$PROJECT_REAL/tools/info/024_inspecionar_diretorios_probe_app_scope.py"
if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
    printf '%s\n' "ERRO: coletor read-only 024 inválido." >&2
    exit 1
fi
exec python3 "$COLLECTOR"
