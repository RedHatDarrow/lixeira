#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ ! -L "$ROOT/PROJETO" || ! -d "$ROOT/setup" || -L "$ROOT/setup" ]]; then
    printf '%s\n' "ERRO: estrutura raiz PROJETO/setup inválida." >&2
    exit 1
fi

command -v realpath >/dev/null 2>&1 || {
    printf '%s\n' "ERRO: realpath não está disponível." >&2
    exit 1
}
PROJECT_REAL="$(realpath -e -- "$ROOT/PROJETO")"
SETUP_REAL="$(realpath -e -- "$ROOT/setup")"
if [[ "$PROJECT_REAL" != "$SETUP_REAL" ]]; then
    printf '%s\n' "ERRO: PROJETO não aponta para setup/." >&2
    exit 1
fi

if [[ "$EUID" -eq 0 ]]; then
    printf '%s\n' "ERRO: execute como usuário normal da sessão, sem sudo." >&2
    exit 1
fi

command -v python3 >/dev/null 2>&1 || {
    printf '%s\n' "ERRO: python3 não está disponível." >&2
    exit 1
}

PROBE="$PROJECT_REAL/tools/maintenance/002_validar_dropin_app_scope.py"
if [[ ! -f "$PROBE" || -L "$PROBE" ]]; then
    printf '%s\n' "ERRO: prova temporária ausente ou insegura." >&2
    exit 1
fi

# Isolated handoff: run only the guarded temporary app-scope probe.
# It does not install the production app-.scope policy.
exec python3 "$PROBE"
