#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT_DIR="${ROOT_DIR}/setup"
COLLECTOR="${PROJECT_DIR}/tools/info/012_auditar_scopes_transitorios_readonly.py"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute ./NEXT.sh como usuário normal, sem sudo." >&2
    exit 2
fi

if [[ ! -f "${COLLECTOR}" || -L "${COLLECTOR}" ]]; then
    printf '%s\n' "ERRO: coletor ausente ou caminho inseguro." >&2
    exit 1
fi

export PYTHONDONTWRITEBYTECODE=1
exec python3 "${COLLECTOR}"
