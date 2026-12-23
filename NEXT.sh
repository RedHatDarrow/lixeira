#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT_DIR="$ROOT_DIR/setup"
COLLECTOR="$PROJECT_DIR/tools/info/016_auditar_runtime_politica_apps_readonly.py"

fail() {
    local message="$1"
    local code="${2:-1}"
    printf 'ERRO: %s\n' "$message" >&2
    exit "$code"
}

if (( EUID == 0 )); then
    fail "execute ./NEXT.sh como usuário normal, sem sudo." 2
fi

if [[ ! -d "$PROJECT_DIR" || -L "$PROJECT_DIR" ]]; then
    fail "diretório setup/ ausente ou caminho inseguro."
fi

if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
    fail "coletor runtime ausente ou caminho inseguro."
fi

if ! command -v python3 >/dev/null 2>&1; then
    fail "python3 não está disponível."
fi

if [[ ! -t 0 || ! -t 1 ]]; then
    fail "execute ./NEXT.sh em um terminal interativo."
fi

export PYTHONDONTWRITEBYTECODE=1
cd -- "$PROJECT_DIR"
exec python3 "$COLLECTOR"
