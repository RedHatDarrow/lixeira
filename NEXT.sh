#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "$BASH_SOURCE")" && pwd -P)"
PROJECT_DIR="$ROOT_DIR/setup"
COLLECTOR="$PROJECT_DIR/tools/info/015_instalar_catalogo_scopes.py"
PHASE08="$PROJECT_DIR/src/08_app_policy.py"
PREFLIGHT="$PROJECT_DIR/tools/info/014_preflight_catalogo_scopes_readonly.py"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute ./NEXT.sh como usuário normal, sem sudo." >&2
    exit 2
fi

if [[ ! -d "$PROJECT_DIR" || -L "$PROJECT_DIR" ]]; then
    printf '%s\n' "ERRO: diretório do projeto ausente ou caminho inseguro." >&2
    exit 1
fi

for required_file in "$COLLECTOR" "$PHASE08" "$PREFLIGHT"; do
    if [[ ! -f "$required_file" || -L "$required_file" ]]; then
        printf '%s\n' "ERRO: arquivo necessário ausente ou caminho inseguro." >&2
        exit 1
    fi
done

if [[ ! -t 0 || ! -t 1 ]]; then
    printf '%s\n' "ERRO: execute ./NEXT.sh em um terminal interativo." >&2
    exit 2
fi

export PYTHONDONTWRITEBYTECODE=1
cd -- "$PROJECT_DIR"
exec python3 "$COLLECTOR"
