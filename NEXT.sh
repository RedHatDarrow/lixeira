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

PREFLIGHT="${PROJECT_DIR}/tools/info/014_preflight_catalogo_scopes_readonly.py"
INSTALLER="${PROJECT_DIR}/tools/info/015_instalar_catalogo_scopes.py"
COLLECTOR="${PROJECT_DIR}/tools/info/012_auditar_scopes_transitorios_readonly.py"

for script in "${PREFLIGHT}" "${INSTALLER}" "${COLLECTOR}"; do
    if [[ -L "${script}" || ! -f "${script}" ]]; then
        printf 'ERRO: script ausente ou caminho inseguro: %s\n' "${script}" >&2
        exit 1
    fi
done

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

printf '%s\n' 'Atualização incremental do catálogo systemd — Ghostty.' 'Execute este NEXT.sh em um terminal diferente do Ghostty (por exemplo, Kitty).' 'O preflight verifica o plano esperado: CREATE=1, KEEP=13, UPDATE=1, REMOVE=0.' 'Se algum gate falhar, o instalador não aplica a sincronização e o script para.' 'Firefox permanece sem regra nova; nenhum padrão será inferido sem evidência.'
printf '\n'
printf '%s\n' 'Etapa 1/3: preflight read-only do catálogo.'
python3 "${PREFLIGHT}"

printf '%s\n' 'Etapa 2/3: instalação incremental protegida pelo identity-v3.'
python3 "${INSTALLER}"

printf '%s\n' 'A instalação terminou com PASS.' 'Agora feche todas as janelas/sessões do Ghostty e abra-o novamente pelo caminho habitual.' 'Mantenha o Firefox aberto pelo caminho normal, se possível.' 'Não feche o terminal que está executando este script.' 'A auditoria seguinte é somente leitura; não inicia, encerra ou move aplicativos.'
read -r -p 'Pressione Enter depois de reabrir o Ghostty (Ctrl+C cancela a auditoria): ' _

printf '%s\n' 'Etapa 3/3: auditoria read-only das unidades e scopes carregados.'
exec python3 "${COLLECTOR}"
