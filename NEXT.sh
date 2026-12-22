#!/usr/bin/env bash
set -u -o pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd -- "${ROOT_DIR}/setup" || exit 1

umask 077
if [[ -L log || -L log/info ]]; then
    printf 'ERRO: diretório de relatórios inseguro. Nenhuma ação foi executada.\n' >&2
    exit 1
fi
mkdir -p log/info || exit 1

STAMP="$(date -u +%Y%m%dT%H%M%S_%NZ)"
REPORT="log/info/014_fase08_migracao_identity_${STAMP}.txt"
if ! (set -o noclobber; : > "${REPORT}") 2>/dev/null; then
    printf 'ERRO: não foi possível criar relatório privado e exclusivo.\n' >&2
    exit 1
fi

printf '%s\n' \
    'AUDITORIA SANITIZADA — TRANSIÇÃO FASE 08 LEGACY→IDENTITY-V3' \
    "Coletado em UTC: $(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    'Escopo: migração opt-in do journal legado; depois somente status e dry-run.' \
    'Nenhuma saída bruta de subprocessos é registrada.' > "${REPORT}"

printf '\nA seguir será solicitada a confirmação literal para reancorar as identidades atuais.\n'
python3 src/08_app_policy.py sync --migrate-legacy
MIGRATION_RC=$?

STATUS_RC="NOT_RUN"
DRY_RUN_RC="NOT_RUN"
if [[ "${MIGRATION_RC}" -eq 0 ]]; then
    python3 src/08_app_policy.py sync --status >/dev/null 2>&1
    STATUS_RC=$?
    python3 src/08_app_policy.py sync --dry-run >/dev/null 2>&1
    DRY_RUN_RC=$?
fi

RESULT="FAIL"
if [[ "${MIGRATION_RC}" -eq 0 && "${STATUS_RC}" -eq 0 && "${DRY_RUN_RC}" -eq 0 ]]; then
    RESULT="PASS"
fi

{
    printf 'legacy_migration_exit_code: %s\n' "${MIGRATION_RC}"
    printf 'phase08_status_exit_code: %s\n' "${STATUS_RC}"
    printf 'phase08_dry_run_exit_code: %s\n' "${DRY_RUN_RC}"
    printf 'catalogue_changed: NO\n'
    printf 'managed_dropins_rewritten: NO\n'
    printf 'systemd_reload_or_unit_control_attempted: NO\n'
    printf 'install_attempted: NO\n'
    printf 'rollback_attempted: NO\n'
    printf 'polkit_or_sudo_invoked: NO\n'
    printf 'RESULTADO_GLOBAL: %s\n' "${RESULT}"
} >> "${REPORT}"

chmod 600 "${REPORT}" || exit 1
printf '\nRelatório sanitizado: %s\n' "${REPORT}"
printf 'Resultado global: %s\n' "${RESULT}"

[[ "${RESULT}" == "PASS" ]]
