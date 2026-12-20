#!/usr/bin/env bash
# Validation requested for the manual Hyprland setup runner.
# Run from the repository root with: bash NEXT.sh
# This script collects sanitized startup references and runs tests/compilation only;
# it does not install setup policies or edit host startup configuration.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if [[ -d "$ROOT_DIR/PROJETO" ]]; then
    PROJECT_DIR="$ROOT_DIR/PROJETO"
elif [[ -d "$ROOT_DIR/setup" ]]; then
    PROJECT_DIR="$ROOT_DIR/setup"
else
    printf 'ERRO: diretório setup/ não encontrado na raiz do repositório.\n' >&2
    exit 1
fi

LOG_DIR="$PROJECT_DIR/log/migration"
[[ ! -L "$PROJECT_DIR/log" && ! -L "$LOG_DIR" ]] || {
    printf 'ERRO: diretório de relatório não pode ser symlink.\n' >&2
    exit 1
}
mkdir -p -- "$LOG_DIR"

STAMP="$(date -u '+%Y%m%dT%H%M%SZ')"
REPORT="$LOG_DIR/006_validacao_runner_manual_${STAMP}.txt"
if [[ -e "$REPORT" || -L "$REPORT" ]]; then
    printf 'ERRO: relatório já existe; não será sobrescrito: %s\n' "$REPORT" >&2
    exit 1
fi

{
    printf '%s\n' 'VALIDAÇÃO DO RUNNER MANUAL'
    printf 'Data UTC: %s\n' "$STAMP"
    printf 'Escopo: coletor sanitizado do autostart, testes unitários e compilação Python.'
    printf '\n'
    printf '%s\n' 'Nenhuma opção --install será executada.'
    printf '%s\n' 'Nenhum drop-in, serviço ou política do sistema será alterado.'
    printf '\n'
} | tee "$REPORT"

cd -- "$PROJECT_DIR"
export PYTHONPATH="$PROJECT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1

set +e
python3 tools/info/002_hyprland_setup_autostart.py 2>&1 | tee -a "$REPORT"
INFO_STATUS=${PIPESTATUS[0]}
set -e
printf '\nAutostart collector exit status: %s\n' "$INFO_STATUS" | tee -a "$REPORT"

set +e
python3 -m unittest discover -s tests -v 2>&1 | tee -a "$REPORT"
TEST_STATUS=${PIPESTATUS[0]}
set -e
printf '\nUnittest exit status: %s\n' "$TEST_STATUS" | tee -a "$REPORT"

set +e
python3 -m compileall -q src 2>&1 | tee -a "$REPORT"
COMPILE_STATUS=${PIPESTATUS[0]}
set -e
printf 'Compileall exit status: %s\n' "$COMPILE_STATUS" | tee -a "$REPORT"

if (( INFO_STATUS != 0 || TEST_STATUS != 0 || COMPILE_STATUS != 0 )); then
    printf '\nRESULT=FAIL\n' | tee -a "$REPORT"
    printf 'Validação falhou. Consulte: %s\n' "$REPORT" >&2
    exit 1
fi

printf '\nRESULT=PASS\n' | tee -a "$REPORT"
printf 'Relatório criado: %s\n' "$REPORT"
