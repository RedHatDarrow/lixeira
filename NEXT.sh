#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT_DIR="${ROOT_DIR}/setup"
COLLECTOR="${PROJECT_DIR}/tools/info/014_preflight_catalogo_scopes_readonly.py"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute ./NEXT.sh como usuário normal, sem sudo." >&2
    exit 2
fi

if [[ ! -d "${PROJECT_DIR}" || -L "${PROJECT_DIR}" ]]; then
    printf '%s\n' "ERRO: diretório do projeto ausente ou caminho inseguro." >&2
    exit 1
fi

if [[ ! -f "${COLLECTOR}" || -L "${COLLECTOR}" ]]; then
    printf '%s\n' "ERRO: coletor ausente ou caminho inseguro." >&2
    exit 1
fi

export PYTHONDONTWRITEBYTECODE=1
cd -- "${PROJECT_DIR}"
exec python3 "${COLLECTOR}"
