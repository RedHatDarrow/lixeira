#!/usr/bin/env bash
set -Eeuo pipefail

readonly REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
readonly PROJECT_LINK="$REPO_ROOT/PROJETO"

if (( EUID == 0 )); then
  printf 'ERRO: execute como usuário normal, sem sudo.\n' >&2
  exit 2
fi

if [[ ! -d "$PROJECT_LINK" || ! -d "$REPO_ROOT/setup" ]]; then
  printf 'ERRO: diretório PROJETO/setup não encontrado na raiz do repositório.\n' >&2
  exit 2
fi

PROJECT_ROOT="$(cd -- "$PROJECT_LINK" && pwd -P)"
EXPECTED_PROJECT_ROOT="$(cd -- "$REPO_ROOT/setup" && pwd -P)"
if [[ "$PROJECT_ROOT" != "$EXPECTED_PROJECT_ROOT" ]]; then
  printf 'ERRO: o link PROJETO não aponta para a pasta setup esperada.\n' >&2
  exit 2
fi

readonly COLLECTOR="$PROJECT_ROOT/tools/info/016_auditar_runtime_politica_apps_readonly.py"
if [[ ! -f "$COLLECTOR" || -L "$COLLECTOR" ]]; then
  printf 'ERRO: coletor runtime 016 ausente ou inseguro.\n' >&2
  exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
  printf 'ERRO: python3 não encontrado.\n' >&2
  exit 2
fi

printf 'Handoff somente leitura: auditoria runtime da política de aplicativos.\n'
printf 'Nenhuma instalação, alteração de unidade ou controle de cgroup será executado.\n'
exec python3 "$COLLECTOR"
