#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if [[ ! -L "$ROOT/PROJETO" ]]; then
    printf '%s\n' "ERRO: PROJETO não é um symlink." >&2
    exit 1
fi

if [[ ! -d "$ROOT/setup" || -L "$ROOT/setup" ]]; then
    printf '%s\n' "ERRO: setup/ não é um diretório real." >&2
    exit 1
fi

if ! command -v realpath >/dev/null 2>&1; then
    printf '%s\n' "ERRO: realpath não está disponível." >&2
    exit 1
fi

if ! PROJECT_REAL="$(realpath -e -- "$ROOT/PROJETO")"; then
    printf '%s\n' "ERRO: não foi possível resolver PROJETO." >&2
    exit 1
fi

if ! SETUP_REAL="$(realpath -e -- "$ROOT/setup")"; then
    printf '%s\n' "ERRO: não foi possível resolver setup/." >&2
    exit 1
fi

if [[ "$PROJECT_REAL" != "$SETUP_REAL" ]]; then
    printf '%s\n' "ERRO: PROJETO não aponta para setup/." >&2
    exit 1
fi

PROBE="$PROJECT_REAL/tools/maintenance/002_validar_dropin_app_scope.py"
if [[ ! -f "$PROBE" || -L "$PROBE" ]]; then
    printf '%s\n' "ERRO: ferramenta temporária de validação não encontrada." >&2
    exit 1
fi

exec python3 "$PROBE"
