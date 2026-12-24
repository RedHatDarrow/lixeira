#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if [[ "${EUID}" -eq 0 ]]; then
  printf '%s\n' "ERRO: execute como usuário normal, sem sudo." >&2
  exit 1
fi

PROJECT_LINK="$ROOT_DIR/PROJETO"
EXPECTED_PROJECT="$ROOT_DIR/setup"

if [[ ! -L "$PROJECT_LINK" ]]; then
  printf '%s\n' "ERRO: PROJETO não é o symlink esperado." >&2
  exit 1
fi

if ! PROJECT_ROOT="$(readlink -f -- "$PROJECT_LINK" 2>/dev/null)"; then
  printf '%s\n' "ERRO: não foi possível resolver PROJETO." >&2
  exit 1
fi

if [[ "$PROJECT_ROOT" != "$EXPECTED_PROJECT" ]]; then
  printf '%s\n' "ERRO: PROJETO não resolve para setup/." >&2
  exit 1
fi

COLLECTOR="$PROJECT_ROOT/tools/info/019_auditar_kio_dolphin_readonly.py"

if [[ -L "$COLLECTOR" || ! -f "$COLLECTOR" ]]; then
  printf '%s\n' "ERRO: coletor 019 ausente ou não regular." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' "ERRO: python3 não encontrado." >&2
  exit 1
fi

printf '%s\n' "Auditoria KIO read-only: mantenha uma transferência já iniciada no Dolphin durante a coleta."
printf '%s\n' "Amostragem: 60 segundos. Não use sudo; o coletor não inicia nem controla a transferência."

exec python3 "$COLLECTOR"
