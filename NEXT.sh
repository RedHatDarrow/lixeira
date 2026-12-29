#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if [[ "${EUID}" -eq 0 ]]; then
    printf '%s\n' 'ERRO: execute como usuário normal, sem sudo.' >&2
    exit 1
fi

if [[ ! -L "${ROOT_DIR}/PROJETO" ]]; then
    printf '%s\n' 'ERRO: PROJETO não é o link simbólico esperado na raiz.' >&2
    exit 1
fi

if ! PROJECT_DIR="$(readlink -f -- "${ROOT_DIR}/PROJETO")" || ! EXPECTED_DIR="$(readlink -f -- "${ROOT_DIR}/setup")" || [[ -z "${PROJECT_DIR}" || "${PROJECT_DIR}" != "${EXPECTED_DIR}" ]]; then
    printf '%s\n' 'ERRO: PROJETO não resolve para setup/.' >&2
    exit 1
fi

COLLECTOR="${PROJECT_DIR}/tools/info/022_auditar_firefox_proc_cgroups_readonly.py"
if [[ -L "${COLLECTOR}" || ! -f "${COLLECTOR}" ]]; then
    printf '%s\n' 'ERRO: coletor ausente ou caminho inseguro.' >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'ERRO: python3 não encontrado.' >&2
    exit 1
fi

if [[ ! -t 0 || ! -t 1 ]]; then
    printf '%s\n' 'ERRO: execute NEXT.sh em um terminal interativo.' >&2
    exit 1
fi

export PYTHONDONTWRITEBYTECODE=1
cd -- "${ROOT_DIR}"

printf '%s\n' \
    'Auditoria read-only de processos Firefox e cgroups.' \
    'Abra o Firefox pelo caminho habitual e mantenha-o aberto durante a coleta.' \
    'Execute como usuário normal, sem sudo; nenhum processo será iniciado ou encerrado.' \
    'Unidades encontradas serão exibidas somente neste terminal e não serão gravadas no relatório.'
printf '\n'
read -r -p 'Pressione Enter quando o Firefox estiver aberto: ' _
exec python3 "${COLLECTOR}"
