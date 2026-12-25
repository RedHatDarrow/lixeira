#!/usr/bin/env bash
set -Eeuo pipefail

# Execute exclusivamente a auditoria runtime sanitizada, como usuário normal.
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if (( EUID == 0 )); then
    printf '%s\n' "ERRO: execute este coletor como usuário normal, sem sudo."
    exit 2
fi

PROJECT_LINK="$ROOT/PROJETO"
if [[ ! -L "$PROJECT_LINK" ]]; then
    printf '%s\n' "ERRO: PROJETO não é o symlink esperado."
    exit 1
fi

PROJECT="$(readlink -f -- "$PROJECT_LINK")"
if [[ "$PROJECT" != "$ROOT/setup" || -L "$PROJECT" || ! -d "$PROJECT" ]]; then
    printf '%s\n' "ERRO: PROJETO não resolve com segurança para setup/."
    exit 1
fi

COLLECTOR="$PROJECT/tools/info/016_auditar_runtime_politica_apps_readonly.py"
if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
    printf '%s\n' "ERRO: coletor runtime 016 ausente ou inseguro."
    exit 1
fi

exec python3 "$COLLECTOR" --duration-seconds 300
