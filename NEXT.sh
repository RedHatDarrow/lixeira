#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd -- "${ROOT_DIR}/setup"

umask 077
export PYTHONDONTWRITEBYTECODE=1

if (( EUID == 0 )); then
    printf 'ERRO: execute como usuário normal, sem sudo. Nenhuma ação foi executada.\n' >&2
    exit 1
fi

if [[ ! -t 0 || ! -t 1 ]]; then
    printf 'ERRO: a transição exige terminal interativo. Nenhuma ação foi executada.\n' >&2
    exit 1
fi

if python3 src/08_app_policy.py sync --migrate-legacy; then
    migration_exit_code=0
else
    migration_exit_code=$?
fi

printf '\nA CLI terminou com código %s. Iniciando verificação somente leitura.\n' "${migration_exit_code}"

exec python3 tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py --migration-exit-code "${migration_exit_code}"
