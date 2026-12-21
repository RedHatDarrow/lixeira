#!/usr/bin/env bash
# Validate phase-02 recovery tests without installing or changing system policy.
# Run from the repository root with: bash NEXT.sh
set -Eeuo pipefail

if (( EUID == 0 )); then
    printf 'ERRO: execute como usuário normal, sem sudo.\n' >&2
    exit 2
fi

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
REPORT="$LOG_DIR/008_validacao_fase02_recovery_${STAMP}.txt"
if [[ -e "$REPORT" || -L "$REPORT" ]]; then
    printf 'ERRO: relatório já existe; não será sobrescrito: %s\n' "$REPORT" >&2
    exit 1
fi

sanitize_output() {
    python3 -c '
import os
import re
import sys
from pathlib import Path

homes = {str(Path.home()), os.environ.get("HOME", "")}
homes.discard("")
uid = os.getuid()
for line in sys.stdin:
    for home in sorted(homes, key=len, reverse=True):
        line = line.replace(home, "$HOME")
    line = re.sub(rf"user-{uid}\.slice", "user-<UID>.slice", line)
    line = re.sub(rf"user@{uid}\.service", "user@<UID>.service", line)
    sys.stdout.write(line)
'
}

{
    printf '%s\n' 'VALIDAÇÃO DE TESTES DE RECUPERAÇÃO DA FASE 02'
    printf 'Data UTC: %s\n' "$STAMP"
    printf '%s\n' 'Escopo: testes focados da fase 02, suíte completa, compilação, status e dry-run.'
    printf '%s\n' 'Nenhuma opção --install, --auto-install ou --rollback será executada.'
    printf '%s\n' 'Nenhum drop-in, serviço, cgroup ou política do sistema será alterado.'
    printf '%s\n' 'Status/dry-run podem atualizar somente logs e locks privados do usuário.'
    printf '\n'
} | tee "$REPORT"

cd -- "$PROJECT_DIR"
export PYTHONPATH="$PROJECT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1

set +e
python3 -m unittest discover -s tests -p 'test_phase02.py' -v 2>&1 | sanitize_output | tee -a "$REPORT"
PHASE02_TEST_STATUS=${PIPESTATUS[0]}
set -e
printf '\nPhase-02 unittest exit status: %s\n' "$PHASE02_TEST_STATUS" | tee -a "$REPORT"

set +e
python3 -m unittest discover -s tests -v 2>&1 | sanitize_output | tee -a "$REPORT"
TEST_STATUS=${PIPESTATUS[0]}
set -e
printf '\nFull unittest exit status: %s\n' "$TEST_STATUS" | tee -a "$REPORT"

set +e
python3 -m compileall -q src 2>&1 | sanitize_output | tee -a "$REPORT"
COMPILE_STATUS=${PIPESTATUS[0]}
set -e
printf 'Compileall exit status: %s\n' "$COMPILE_STATUS" | tee -a "$REPORT"

set +e
python3 src/02_session_memory_low.py --status 2>&1 | sanitize_output | tee -a "$REPORT"
STATUS_STATUS=${PIPESTATUS[0]}
set -e
printf 'Phase-02 status exit status: %s\n' "$STATUS_STATUS" | tee -a "$REPORT"

set +e
python3 src/02_session_memory_low.py --dry-run 2>&1 | sanitize_output | tee -a "$REPORT"
DRY_RUN_STATUS=${PIPESTATUS[0]}
set -e
printf 'Phase-02 dry-run exit status: %s\n' "$DRY_RUN_STATUS" | tee -a "$REPORT"

if (( PHASE02_TEST_STATUS != 0 || TEST_STATUS != 0 || COMPILE_STATUS != 0 || STATUS_STATUS != 0 || DRY_RUN_STATUS != 0 )); then
    printf '\nRESULT=FAIL\n' | tee -a "$REPORT"
    printf 'Validação falhou. Consulte: %s\n' "$REPORT" >&2
    exit 1
fi

printf '\nRESULT=PASS\n' | tee -a "$REPORT"
printf 'Relatório criado: %s\n' "$REPORT"
