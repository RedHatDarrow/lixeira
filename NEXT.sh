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

PREFLIGHT="$PROJECT_DIR/tools/info/014_preflight_catalogo_scopes_readonly.py"
INSTALLER="$PROJECT_DIR/tools/info/015_instalar_catalogo_scopes.py"
AUDITOR="$PROJECT_DIR/tools/info/012_auditar_scopes_transitorios_readonly.py"

for script in "$PREFLIGHT" "$INSTALLER" "$AUDITOR"; do
    [[ -f "$script" && ! -L "$script" ]] || fail "Ferramenta necessária ausente ou insegura."
done

printf '\n[1/3] Preflight read-only do catálogo e do plano identity-v3.\n'
python3 -B "$PREFLIGHT"

printf '\n[2/3] Instalação guardada da política app-*.scope.\n'
python3 -B "$INSTALLER"

printf '\n[3/3] Auditoria read-only das unidades após a sincronização.\n'
python3 -B "$AUDITOR"

printf '\nHandoff concluído. Consulte os relatórios sanitizados em setup/log/info/.\n'
printf 'Nenhum aplicativo foi encerrado ou reiniciado por este script.\n'
