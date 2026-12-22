#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "$\{BASH_SOURCE[0]}")" && pwd -P)"
cd -- "$\{ROOT_DIR}/setup"

umask 077
export PYTHONDONTWRITEBYTECODE=1

if (( EUID == 0 )); then
    printf 'ERRO: execute como usuário normal, sem sudo. Nenhuma coleta foi executada.\n' >&2
    exit 1
fi

exec python3 tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py
