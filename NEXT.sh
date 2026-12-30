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

COLLECTOR="$PROJECT_DIR/tools/info/020_observar_responsividade_readonly.py"
[[ -f "$COLLECTOR" && ! -L "$COLLECTOR" ]] || fail "Coletor 020 ausente ou inseguro."

printf '\nObservação de responsividade: janela 900 segundos, intervalo 10 segundos.\n'
printf 'Use o desktop normalmente; não gere carga artificial.\n'
printf 'Marcadores opcionais: 0 normal, 1 pequeno atraso, 2 lentidão perceptível, 3 travamento severo; q encerra cedo.\n\n'

python3 -B "$COLLECTOR" --duration-seconds 900 --interval-seconds 10

printf '\nObservação concluída. Consulte o relatório sanitizado 024 em setup/log/info/.\n'
printf 'Nenhuma unidade, propriedade, configuração ou cgroup foi alterado.\n'
