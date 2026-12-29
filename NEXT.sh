#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT_LINK="${ROOT_DIR}/PROJETO"
PROJECT_DIR="${ROOT_DIR}/setup"
COLLECTOR="${PROJECT_DIR}/tools/info/023_auditar_scopes_process_cgroups_readonly.py"

if [[ "${EUID}" -eq 0 ]]; then
    printf 'ERRO: execute esta auditoria como usuário normal, sem sudo.\n' >&2
    exit 1
fi

if [[ ! -L "${PROJECT_LINK}" ]]; then
    printf 'ERRO: o symlink PROJETO esperado não foi encontrado.\n' >&2
    exit 1
fi

if [[ -L "${PROJECT_DIR}" || ! -d "${PROJECT_DIR}" ]]; then
    printf 'ERRO: o diretório setup/ não é válido.\n' >&2
    exit 1
fi

if ! command -v realpath >/dev/null 2>&1; then
    printf 'ERRO: realpath não foi encontrado no PATH.\n' >&2
    exit 1
fi

if ! PROJECT_TARGET="$(realpath -e -- "${PROJECT_LINK}")" || ! PROJECT_EXPECTED="$(realpath -e -- "${PROJECT_DIR}")"; then
    printf 'ERRO: não foi possível resolver o symlink PROJETO com segurança.\n' >&2
    exit 1
fi

if [[ "${PROJECT_TARGET}" != "${PROJECT_EXPECTED}" ]]; then
    printf 'ERRO: o symlink PROJETO não resolve para o diretório setup/.\n' >&2
    exit 1
fi

if [[ -L "${COLLECTOR}" || ! -f "${COLLECTOR}" ]]; then
    printf 'ERRO: o coletor 023 não está disponível como arquivo regular.\n' >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    printf 'ERRO: python3 não foi encontrado no PATH.\n' >&2
    exit 1
fi

exec python3 "${COLLECTOR}"
