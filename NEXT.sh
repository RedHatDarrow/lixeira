#!/usr/bin/env bash
set -Eeuo pipefail

fail() {
    printf 'ERRO: %s\n' "$*" >&2
    exit 1
}

command -v realpath >/dev/null 2>&1 || fail "realpath não está disponível."
command -v python3 >/dev/null 2>&1 || fail "python3 não está disponível."

SCRIPT_PATH="$(realpath -e -- "$0")" || fail "Não foi possível resolver o caminho do NEXT.sh."
REPOSITORY_ROOT="$(dirname -- "$SCRIPT_PATH")"
PROJECT_DIR="$REPOSITORY_ROOT/setup"
PROJECT_LINK="$REPOSITORY_ROOT/PROJETO"

[[ -L "$PROJECT_LINK" ]] || fail "PROJETO não é um symlink."
EXPECTED_PROJECT="$(realpath -e -- "$PROJECT_DIR")" || fail "Diretório setup/ não foi encontrado."
LINKED_PROJECT="$(realpath -e -- "$PROJECT_LINK")" || fail "Symlink PROJETO não pode ser resolvido."
[[ "$LINKED_PROJECT" == "$EXPECTED_PROJECT" ]] || fail "PROJETO não aponta para setup/."
[[ -d "$PROJECT_DIR" && ! -L "$PROJECT_DIR" ]] || fail "setup/ não é um diretório real."

(( EUID != 0 )) || fail "Execute como usuário normal, nunca como root."
[[ -t 0 && -t 1 ]] || fail "Execute em um terminal interativo da sessão do usuário."

COLLECTOR="$PROJECT_DIR/tools/info/023_auditar_scopes_process_cgroups_readonly.py"
[[ -f "$COLLECTOR" && ! -L "$COLLECTOR" ]] || fail "Coletor 023 ausente ou inseguro."

printf '\nExecutando auditoria read-only de identidade dos scopes.\n'
python3 -B "$COLLECTOR"

printf '\nAuditoria concluída. Consulte o relatório sanitizado 027 em setup/log/info/.\n'
printf 'Nenhum processo, unidade, cgroup ou configuração foi controlado.\n'
