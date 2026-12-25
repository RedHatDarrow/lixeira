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

if ! PROJECT_DIR="$(readlink -f -- "${ROOT_DIR}/PROJETO")" || \
   ! EXPECTED_DIR="$(readlink -f -- "${ROOT_DIR}/setup")" || \
   [[ -z "${PROJECT_DIR}" || "${PROJECT_DIR}" != "${EXPECTED_DIR}" ]]; then
    printf '%s\n' 'ERRO: PROJETO não resolve para setup/.' >&2
    exit 1
fi

COLLECTOR="${PROJECT_DIR}/tools/info/012_auditar_scopes_transitorios_readonly.py"
if [[ ! -f "${COLLECTOR}" ]]; then
    printf '%s\n' 'ERRO: coletor 012 não encontrado.' >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'ERRO: python3 não encontrado.' >&2
    exit 1
fi

if [[ ! -t 0 ]]; then
    printf '%s\n' 'ERRO: execute NEXT.sh em um terminal interativo.' >&2
    exit 1
fi

printf '\n%s\n' \
    'Auditoria somente leitura de unidades systemd — Ghostty e Firefox.' \
    '1. Abra os aplicativos pelos caminhos habituais (atalhos, menus ou runapp).' \
    '2. Mantenha os aplicativos abertos; não é necessário fechar nem reiniciar processos.' \
    '3. Volte a este terminal e pressione Enter para coletar a fotografia.' \
    'O script não inicia, encerra ou move aplicativos e não altera políticas/configurações.' \
    'O relatório descarta nomes dinâmicos, PIDs, caminhos, argumentos e ambiente.'

read -r -p 'Pressione Enter quando Ghostty e Firefox estiverem abertos (Ctrl+C cancela): ' _
exec python3 "${COLLECTOR}"
